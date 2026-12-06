"""Score saved runs against a completed copy of judging_pool.tsv."""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

from evaluation.run import metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("judgments", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("evaluation/results/runs.json"))
    parser.add_argument("--allow-subset", action="store_true",
                        help="score only topics with judgments; each judged topic must be complete")
    args = parser.parse_args()
    runs = json.loads(args.runs.read_text())
    if not runs:
        parser.error("No topics in runs file")
    # Profile runs store one ranked list per topic rather than one per system.
    runs = {topic: systems if isinstance(systems, dict) else {"hybrid": systems}
            for topic, systems in runs.items()}
    seen = set()
    grades = {}
    with args.judgments.open(newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"topic", "venue_id", "human_grade"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            missing = sorted(required - set(reader.fieldnames or ()))
            parser.error(f"Missing required column(s): {', '.join(missing)}")
        for row in reader:
            key = row["topic"], row["venue_id"]
            if key in seen:
                parser.error(f"Duplicate pair: {key}")
            seen.add(key)
            value = (row["human_grade"] or "").strip()
            if not value:
                continue
            if value not in {"0", "1", "2"}:
                parser.error(f"Invalid grade for {key}: {value!r}")
            grades[key] = int(value)
    judged = {topic for topic, _ in grades}
    unjudged = runs.keys() - judged
    total = len(runs)
    if args.allow_subset:
        if not judged & runs.keys():
            parser.error("No judged topics to score")
        runs = {topic: systems for topic, systems in runs.items() if topic in judged}
    expected = {(topic, docid) for topic, systems in runs.items()
                for ids in systems.values() for docid in ids}
    if grades.keys() - expected:
        parser.error(f"Unexpected pairs: {sorted(grades.keys() - expected)[:3]}")
    if grades.keys() != expected:
        hint = ("" if args.allow_subset or not unjudged else
                f"; {len(unjudged)} of {total} topics have none"
                " (pass --allow-subset to score only judged topics)")
        parser.error(f"Missing {len(expected - grades.keys())} judgments{hint}")
    if args.allow_subset:
        print(f"Scored {len(runs)} of {total} topics", file=sys.stderr)

    scores = {}
    for topic, systems in runs.items():
        pool = {docid for ids in systems.values() for docid in ids}
        topic_grades = {docid: grades[topic, docid] for docid in pool}
        for name, ids in systems.items():
            scores.setdefault(name, []).append(metrics(ids, topic_grades))
    print(json.dumps({name: {"map_at_10": statistics.mean(ap for ap, _ in values),
                             "ndcg_at_10": statistics.mean(ndcg for _, ndcg in values)}
                      for name, values in scores.items()}, indent=2))


if __name__ == "__main__":
    main()
