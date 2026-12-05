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
    args = parser.parse_args()
    runs = json.loads(args.runs.read_text())
    # Profile runs store one ranked list per topic rather than one per system.
    runs = {topic: systems if isinstance(systems, dict) else {"hybrid": systems}
            for topic, systems in runs.items()}
    grades = {}
    with args.judgments.open(newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["topic"], row["venue_id"]
            value = row["human_grade"].strip()
            if key in grades or value not in {"0", "1", "2"}:
                parser.error(f"Duplicate or ungraded pair: {key}")
            grades[key] = int(value)
    # A judged sample of topics is scored on its own; each judged topic must be complete.
    runs = {topic: systems for topic, systems in runs.items()
            if any(key[0] == topic for key in grades)}
    expected = {(topic, docid) for topic, systems in runs.items()
                for ids in systems.values() for docid in ids}
    if grades.keys() - expected:
        parser.error(f"Unexpected pairs: {sorted(grades.keys() - expected)[:3]}")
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
