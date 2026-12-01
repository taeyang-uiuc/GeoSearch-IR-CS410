"""Run three retrieval methods and evaluate their pooled results."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path
from time import perf_counter


ROOT = Path(__file__).resolve().parents[1]
RADIUS = 3 * 1609.344
DEPTH = 10


def read_topics():
    with (ROOT / "evaluation/topics.tsv").open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def grade(topic, venue, distance):
    labels = {label.strip().lower() for label in (venue.get("label") or "").split(",")}
    if distance > RADIUS or topic["label"] not in labels:
        return 0
    attribute = topic["attribute"]
    return 2 if not attribute or venue.get(attribute) is True else 1


def metrics(ids, grades):
    relevant = sum(value > 0 for value in grades.values())
    hits = precision_sum = 0
    for rank, docid in enumerate(ids, 1):
        if grades[docid] > 0:
            hits += 1
            precision_sum += hits / rank

    def dcg(values):
        return sum((2 ** value - 1) / math.log2(rank + 1)
                   for rank, value in enumerate(values[:DEPTH], 1))

    ideal = dcg(sorted(grades.values(), reverse=True))
    return precision_sum / relevant if relevant else 0, dcg([grades[i] for i in ids]) / ideal if ideal else 0


def main():
    from src.geo.create_geo_index import build_rtree
    from src.search.adapters import load_jsonl_metadata, pyserini_filtered_bm25_search, rtree_candidate_provider
    from src.search.hybrid_search import exponential_distance_decay, haversine_meters, search_restaurants
    from src.text.bm25_search import open_searcher, search_hits

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/results")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    resources = ROOT / "src/resources"
    metadata = load_jsonl_metadata(ROOT / "data/restaurants.jsonl")
    features = json.loads((resources / "restaurant_reviews.geojson").read_text())["features"]
    venues = {f["properties"]["business_id"]: f["properties"] for f in features}
    index, rows = build_rtree(str(resources / "restaurant_reviews.csv"))
    spatial = rtree_candidate_provider(index, rows, metadata_by_id=metadata)
    lucene = open_searcher(ROOT / "geosearch_work/index")
    filtered = pyserini_filtered_bm25_search(lucene)
    decay = exponential_distance_decay(5 * 1609.344)
    runs, qrels, review, per_topic = {}, {}, [], {}
    times = {name: [] for name in ("bm25", "distance", "hybrid")}
    try:
        for topic in read_topics():
            qid, query = topic["id"], topic["query"]
            lat, lon = float(topic["latitude"]), float(topic["longitude"])

            def distance(docid):
                row = metadata[docid]
                return haversine_meters(lat, lon, row["latitude"], row["longitude"])

            def nearest():
                pairs = sorted((distance(row["business_id"]), row["business_id"])
                               for row in spatial(lat, lon, RADIUS)
                               if row["business_id"] in metadata)
                return [docid for meters, docid in pairs if meters <= RADIUS][:DEPTH]

            def both_rankings(spatial_weight=0.25):
                return search_restaurants(
                    query, lat, lon, RADIUS,
                    spatial_candidates=spatial,
                    bm25_search=filtered,
                    distance_decay=decay,
                    candidate_limit=50,
                    top_k=DEPTH,
                    spatial_weight=spatial_weight,
                )

            def hybrid():
                return [row.restaurant_id for row in both_rankings().hybrid_ranking]

            methods = {
                "bm25": lambda: [str(hit.docid) for hit in search_hits(lucene, query, DEPTH)],
                "distance": nearest,
                "hybrid": hybrid,
            }
            comparison = both_rankings()
            rankings = {"radius_bm25": [row.restaurant_id for row in comparison.bm25_ranking[:DEPTH]]}
            for name, retrieve in methods.items():
                rankings[name] = ([row.restaurant_id for row in comparison.hybrid_ranking]
                                  if name == "hybrid" else retrieve())
                for _ in range(3):
                    start = perf_counter()
                    retrieve()
                    times[name].append((perf_counter() - start) * 1000)
            bm25_reference = comparison.bm25_ranking[:DEPTH]
            zero_weight = both_rankings(spatial_weight=0)
            if zero_weight.hybrid_ranking != zero_weight.bm25_ranking[:DEPTH] or [
                row.restaurant_id for row in zero_weight.hybrid_ranking
            ] != [row.restaurant_id for row in bm25_reference]:
                raise RuntimeError(f"{qid}: zero-weight ranking differs from radius-filtered BM25")
            pool = sorted(set().union(*rankings.values()))
            evidence = {docid: distance(docid) for docid in pool}
            grades = {docid: grade(topic, venues.get(docid, {}), evidence[docid]) for docid in pool}
            for docid in pool:
                venue = venues.get(docid, {})
                review.append([qid, docid, metadata[docid]["name"], metadata[docid]["address"],
                               round(evidence[docid]), venue.get("label"),
                               venue.get(topic["attribute"]), ""])
            runs[qid], qrels[qid] = rankings, grades
            per_topic[qid] = {name: dict(zip(("ap_at_10", "ndcg_at_10"), metrics(ids, grades)))
                              for name, ids in rankings.items()}
    finally:
        lucene.close()

    summary = {}
    for name in (*times, "radius_bm25"):
        summary[name] = {
            "map_at_10": statistics.mean(row[name]["ap_at_10"] for row in per_topic.values()),
            "ndcg_at_10": statistics.mean(row[name]["ndcg_at_10"] for row in per_topic.values()),

        }
        if name in times:
            samples = times[name]
            summary[name]["median_ms"] = statistics.median(samples)
            summary[name]["p95_ms"] = sorted(samples)[math.ceil(.95 * len(samples)) - 1]
    for name, data in (("runs", runs), ("proxy_qrels", qrels),
                       ("metrics", {"zero_weight_order_checks_passed": len(runs),
                                    "summary": summary, "per_topic": per_topic})):
        (args.output / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    with (args.output / "judging_pool.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["topic", "venue_id", "name", "address", "distance_m", "label", "attribute_value", "human_grade"])
        writer.writerows(review)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
