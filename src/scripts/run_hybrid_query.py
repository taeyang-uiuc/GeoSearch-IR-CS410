"""Run one end-to-end GeoSearch-IR query from the command line.

Run from the repository root after the Lucene index is available:

    python -m src.scripts.run_hybrid_query \
        --lucene-index geosearch_work/index \
        --query "quiet restaurant with outdoor seating" \
        --latitude 36.12 --longitude -115.17
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from src.search.adapters import (
    load_jsonl_metadata,
    pyserini_filtered_bm25_search,
    rtree_candidate_provider,
)
from src.search.hybrid_search import exponential_distance_decay, search_restaurants
from src.text.bm25_search import INPUT_FILE, WORK_DIR, open_searcher


METERS_PER_MILE = 1_609.344

PROFILES = {
    "lazy":     {"radius_miles": 10, "bm25_weight": 0.25, "spatial_weight": 0.75},
    "moderate": {"radius_miles": 20, "bm25_weight": 0.50, "spatial_weight": 0.50},
    "foodie":   {"radius_miles": 25, "bm25_weight": 0.75, "spatial_weight": 0.25},
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a hybrid restaurant query")
    parser.add_argument("--query", required=True, help="Natural-language restaurant preference")
    parser.add_argument("--latitude", required=True, type=float, help="User latitude")
    parser.add_argument("--longitude", required=True, type=float, help="User longitude")
    parser.add_argument("--profile", choices=PROFILES, default=None,
                        help="User profile (lazy/moderate/foodie). Sets radius, bm25-weight, and spatial-weight. Manual flags override profile values.")
    parser.add_argument("--lucene-index", type=Path, default=WORK_DIR / "index")
    parser.add_argument("--csv", default="src/resources/restaurant_reviews.csv")
    parser.add_argument("--jsonl", type=Path, default=INPUT_FILE)
    parser.add_argument("--radius-miles", type=float, default=None)
    parser.add_argument("--decay-scale-miles", type=float,
                        help="Distance decay scale (defaults to the search radius with a profile, otherwise 5 miles)")
    parser.add_argument("--candidate-limit", type=int, default=20)
    parser.add_argument("--top-k", type=int, default=2)
    parser.add_argument("--bm25-weight", type=float, default=None)
    parser.add_argument("--spatial-weight", type=float, default=None)
    parser.add_argument("--json", action="store_true", help="Write both rankings as JSON only")
    args = parser.parse_args()

    # Apply profile defaults, then let explicit flags override
    base = PROFILES[args.profile] if args.profile else {"radius_miles": 25.0, "bm25_weight": 0.75, "spatial_weight": 0.25}
    if args.radius_miles is None:
        args.radius_miles = base["radius_miles"]
    if args.decay_scale_miles is None:
        args.decay_scale_miles = args.radius_miles if args.profile else 5.0
    if args.bm25_weight is None:
        args.bm25_weight = base["bm25_weight"]
    if args.spatial_weight is None:
        args.spatial_weight = base["spatial_weight"]

    return args


def main() -> None:
    args = parse_args()
    if not args.lucene_index.is_dir():
        raise SystemExit(
            f"Lucene index not found at {args.lucene_index}. "
            "Build it with python -m src.text.bm25_search --build-only."
        )

    from src.geo.create_geo_index import build_rtree

    spatial_index, spatial_rows = build_rtree(args.csv)
    metadata = load_jsonl_metadata(args.jsonl)
    spatial_candidates = rtree_candidate_provider(
        spatial_index,
        spatial_rows,
        metadata_by_id=metadata,
    )
    lucene_searcher = open_searcher(args.lucene_index)

    try:
        results = search_restaurants(
            query=args.query,
            user_latitude=args.latitude,
            user_longitude=args.longitude,
            radius_meters=args.radius_miles * METERS_PER_MILE,
            spatial_candidates=spatial_candidates,
            bm25_search=pyserini_filtered_bm25_search(lucene_searcher),
            distance_decay=exponential_distance_decay(
                args.decay_scale_miles * METERS_PER_MILE
            ),
            candidate_limit=args.candidate_limit,
            top_k=args.top_k,
            bm25_weight=args.bm25_weight,
            spatial_weight=args.spatial_weight,
        )
    finally:
        lucene_searcher.close()

    if args.json:
        print(json.dumps(asdict(results), indent=2))
        return

    print("\n=== BM25 Ranking ===")
    for i, r in enumerate(results.bm25_ranking, 1):
        print(f"{i:>3}. {r.name} | bm25={r.bm25_score:.4f} | dist={r.distance_meters:.0f}m")

    print("\n=== Hybrid Ranking ===")
    for i, r in enumerate(results.hybrid_ranking, 1):
        print(f"{i:>3}. {r.name} | final={r.final_score:.4f} | bm25={r.bm25_score:.4f} | spatial={r.spatial_score:.4f} | dist={r.distance_meters:.0f}m")

    print("\n=== Full JSON (Hybrid) ===")
    print(json.dumps([asdict(r) for r in results.hybrid_ranking], indent=2))


if __name__ == "__main__":
    main()
