"""Score saved runs against a completed copy of judging_pool.tsv."""

import argparse
import csv
import json
import statistics
from pathlib import Path

from evaluation.run import metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("judgments", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("evaluation/results/runs.json"))
    parser.add_argument("--check", action="store_true",
                        help="Report coverage without computing scores")
    args = parser.parse_args()
    runs = json.loads(args.runs.read_text())
    expected = {(topic, docid) for topic, systems in runs.items()
                for ids in systems.values() for docid in ids}
    grades = {}
    seen = set()
    with args.judgments.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"topic", "venue_id", "human_grade"}
        if not required.issubset(reader.fieldnames or ()):
            parser.error("Judgments must contain topic, venue_id, and human_grade columns")
        for row in reader:
            key = row["topic"], row["venue_id"]
            value = row["human_grade"]
            if key not in expected or key in seen:
                parser.error(f"Unexpected or duplicate pair on row {reader.line_num}: {key}")
            if value is None:
                parser.error(f"Missing grade column on row {reader.line_num}")
            seen.add(key)
            value = value.strip()
            if value in {"0", "1", "2"}:
                grades[key] = int(value)
            elif value or not args.check:
                parser.error(f"Invalid or blank grade on row {reader.line_num}: {key}")

    if args.check:
        coverage = {topic: {"graded": 0, "total": 0} for topic in runs}
        for key in expected:
            counts = coverage[key[0]]
            counts["total"] += 1
            counts["graded"] += key in grades
        print(json.dumps({
            "graded": len(grades),
            "total": len(expected),
            "complete": grades.keys() == expected,
            "per_topic": coverage,
        }, indent=2))
        return

    if grades.keys() != expected:
        parser.error(f"Missing {len(expected - grades.keys())} judgments")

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
