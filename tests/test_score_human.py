import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = "topic\tvenue_id\thuman_grade\n"
RUNS = {
    "T1": {"hybrid": ["a", "b"], "bm25": ["b", "c"]},
    "T2": {"hybrid": ["d"], "bm25": ["e"]},
}


class ScoreHumanTests(unittest.TestCase):
    def score(self, sheet, *flags, runs=RUNS):
        with tempfile.TemporaryDirectory() as tmp:
            judgments = Path(tmp, "judgments.tsv")
            judgments.write_text(HEADER + "".join(f"{t}\t{d}\t{g}\n" for t, d, g in sheet))
            runs_path = Path(tmp, "runs.json")
            runs_path.write_text(json.dumps(runs))
            return subprocess.run(
                [sys.executable, "-m", "evaluation.score_human", str(judgments),
                 "--runs", str(runs_path), *flags],
                cwd=ROOT, capture_output=True, text=True)

    def test_complete_judgments_score_every_topic(self):
        result = self.score([("T1", "a", 2), ("T1", "b", 0), ("T1", "c", 1),
                             ("T2", "d", 1), ("T2", "e", 0)])
        self.assertEqual(result.returncode, 0, result.stderr)
        scores = json.loads(result.stdout)
        self.assertEqual(scores["hybrid"]["map_at_10"], 0.75)
        self.assertEqual(scores["bm25"]["map_at_10"], 0.125)

    def test_header_only_sheet_fails_by_default(self):
        result = self.score([])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing 5 judgments", result.stderr)

    def test_partial_topic_coverage_fails_by_default(self):
        result = self.score([("T1", "a", 2), ("T1", "b", 0), ("T1", "c", 1)])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--allow-subset", result.stderr)

    def test_allow_subset_scores_judged_topics_and_reports_count(self):
        result = self.score([("T1", "a", 2), ("T1", "b", 0), ("T1", "c", 1)], "--allow-subset")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hybrid"]["map_at_10"], 0.5)
        self.assertIn("Scored 1 of 2 topics", result.stderr)

    def test_allow_subset_still_requires_complete_judged_topics(self):
        result = self.score([("T1", "a", 2)], "--allow-subset")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing 2 judgments", result.stderr)

    def test_allow_subset_rejects_header_only_sheet(self):
        result = self.score([], "--allow-subset")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No judged topics", result.stderr)

    def test_profile_runs_with_one_list_per_topic(self):
        result = self.score([("T1", "a", 1), ("T1", "b", 0), ("T2", "d", 2)],
                            runs={"T1": ["a", "b"], "T2": ["d"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hybrid"], {"map_at_10": 1.0, "ndcg_at_10": 1.0})

    def test_allow_subset_skips_topics_with_blank_grades(self):
        sheet = [("T1", "a", 2), ("T1", "b", 0), ("T1", "c", 1),
                 ("T2", "d", ""), ("T2", "e", "")]
        default = self.score(sheet)
        self.assertNotEqual(default.returncode, 0)
        self.assertIn("--allow-subset", default.stderr)

        subset = self.score(sheet, "--allow-subset")
        self.assertEqual(subset.returncode, 0, subset.stderr)
        self.assertEqual(json.loads(subset.stdout)["hybrid"]["map_at_10"], 0.5)
        self.assertIn("Scored 1 of 2 topics", subset.stderr)

    def test_allow_subset_rejects_blank_grade_within_judged_topic(self):
        result = self.score([("T1", "a", 2), ("T1", "b", ""), ("T1", "c", "")], "--allow-subset")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing 2 judgments", result.stderr)

    def test_missing_human_grade_column_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            judgments = Path(tmp, "judgments.tsv")
            judgments.write_text("topic\tvenue_id\tproxy_grade\nT1\ta\t2\n")
            runs_path = Path(tmp, "runs.json")
            runs_path.write_text(json.dumps(RUNS))
            result = subprocess.run(
                [sys.executable, "-m", "evaluation.score_human", str(judgments),
                 "--runs", str(runs_path)],
                cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("human_grade", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_grade_and_duplicate_pair_fail_cleanly(self):
        bad = self.score([("T1", "a", 3), ("T1", "b", 0), ("T1", "c", 1)], "--allow-subset")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Invalid grade", bad.stderr)

        dup = self.score([("T1", "a", 2), ("T1", "a", 1), ("T1", "b", 0), ("T1", "c", 1)],
                         "--allow-subset")
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("Duplicate pair", dup.stderr)


if __name__ == "__main__":
    unittest.main()
