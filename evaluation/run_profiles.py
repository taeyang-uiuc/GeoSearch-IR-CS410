"""Run hybrid retrieval for three user profiles and evaluate results.

Profiles differ in how far the user will drive and how they weight text vs distance:
  lazy     -- max 10 miles, prefers nearby (spatial_weight=0.75, bm25_weight=0.25)
  moderate -- max 20 miles, balanced (spatial_weight=0.5,  bm25_weight=0.5)
  foodie   -- max 25 miles, prefers quality (spatial_weight=0.25, bm25_weight=0.75)
"""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
DEPTH = 10
MILES_TO_METERS = 1609.344

PROFILES = {
    "lazy":     {"radius_miles": 10, "bm25_weight": 0.25, "spatial_weight": 0.75},
    "moderate": {"radius_miles": 20, "bm25_weight": 0.50, "spatial_weight": 0.50},
    "foodie":   {"radius_miles": 25, "bm25_weight": 0.75, "spatial_weight": 0.25},
}


def read_topics():
    with (ROOT / "evaluation/topics.tsv").open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def grade(topic, venue, distance, radius_meters):
    labels = {l.strip().lower() for l in (venue.get("label") or "").split(",")}
    if distance > radius_meters or topic["label"] not in labels:
        return 0
    attribute = topic["attribute"]
    return 2 if not attribute or venue.get(attribute) is True else 1


def ap_ndcg(ids, grades):
    relevant = sum(v > 0 for v in grades.values())
    hits = precision_sum = 0
    for rank, docid in enumerate(ids, 1):
        if grades[docid] > 0:
            hits += 1
            precision_sum += hits / rank

    def dcg(vals):
        return sum((2 ** v - 1) / math.log2(r + 1) for r, v in enumerate(vals[:DEPTH], 1))

    ideal = dcg(sorted(grades.values(), reverse=True))
    ap = precision_sum / relevant if relevant else 0
    ndcg = dcg([grades[i] for i in ids]) / ideal if ideal else 0
    return ap, ndcg


def main():
    from src.geo.create_geo_index import build_rtree
    from src.search.adapters import load_jsonl_metadata, pyserini_filtered_bm25_search, rtree_candidate_provider
    from src.search.hybrid_search import exponential_distance_decay, haversine_meters, search_restaurants
    from src.text.bm25_search import open_searcher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/results/profiles")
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

    topics = read_topics()
    all_results = {}

    try:
        for profile_name, profile in PROFILES.items():
            radius_m = profile["radius_miles"] * MILES_TO_METERS
            bm25_w = profile["bm25_weight"]
            spatial_w = profile["spatial_weight"]
            decay = exponential_distance_decay(profile["radius_miles"] * MILES_TO_METERS)

            per_topic = {}
            qrels = {}
            runs = {}
            latencies = []
            judging_rows = []

            for topic in topics:
                qid = topic["id"]
                lat, lon = float(topic["latitude"]), float(topic["longitude"])

                def retrieve():
                    return search_restaurants(
                        topic["query"], lat, lon, radius_m,
                        spatial_candidates=spatial,
                        bm25_search=filtered,
                        distance_decay=decay,
                        candidate_limit=50,
                        top_k=DEPTH,
                        bm25_weight=bm25_w,
                        spatial_weight=spatial_w,
                    )

                result = retrieve()
                ranked_ids = [r.restaurant_id for r in result.hybrid_ranking]

                # warm latency (3 calls)
                for _ in range(3):
                    t0 = perf_counter()
                    retrieve()
                    latencies.append((perf_counter() - t0) * 1000)

                pool = sorted(set(ranked_ids))
                grades = {}
                for docid in pool:
                    row = metadata[docid]
                    dist = haversine_meters(lat, lon, row["latitude"], row["longitude"])
                    grades[docid] = grade(topic, venues.get(docid, {}), dist, radius_m)
                    venue = venues.get(docid, {})
                    judging_rows.append([
                        qid, docid, row["name"], row["address"],
                        round(dist), venue.get("label"),
                        venue.get(topic["attribute"]), grades[docid],
                    ])

                ap, ndcg = ap_ndcg(ranked_ids, grades)
                per_topic[qid] = {"ap_at_10": ap, "ndcg_at_10": ndcg}
                qrels[qid] = grades
                runs[qid] = ranked_ids

            summary = {
                "radius_miles": profile["radius_miles"],
                "bm25_weight": bm25_w,
                "spatial_weight": spatial_w,
                "map_at_10": statistics.mean(v["ap_at_10"] for v in per_topic.values()),
                "ndcg_at_10": statistics.mean(v["ndcg_at_10"] for v in per_topic.values()),
                "median_ms": statistics.median(latencies),
                "p95_ms": sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1],
            }
            all_results[profile_name] = {
                "summary": summary,
                "per_topic": per_topic,
            }

            profile_dir = args.output / profile_name
            profile_dir.mkdir(parents=True, exist_ok=True)
            (profile_dir / "runs.json").write_text(json.dumps(runs, indent=2) + "\n")
            (profile_dir / "qrels.json").write_text(json.dumps(qrels, indent=2) + "\n")
            (profile_dir / "metrics.json").write_text(json.dumps({"summary": summary, "per_topic": per_topic}, indent=2) + "\n")
            with (profile_dir / "judging_pool.tsv").open("w", newline="") as f:
                w = csv.writer(f, delimiter="\t")
                w.writerow(["topic", "venue_id", "name", "address", "distance_m", "label", "attribute_value", "proxy_grade"])
                w.writerows(judging_rows)

            print(f"\n=== {profile_name.upper()} ===")
            print(json.dumps(summary, indent=2))

    finally:
        lucene.close()

    (args.output / "all_profiles.json").write_text(json.dumps(all_results, indent=2) + "\n")
    return all_results


if __name__ == "__main__":
    main()
