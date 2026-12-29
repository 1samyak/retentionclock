import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from retentionclock import evaluate

FIXTURE = Path(__file__).resolve().parents[1] / "examples/fictional-records.json"


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.s = json.loads(FIXTURE.read_text())

    def first(self):
        return evaluate(self.s)["decisions"][0]

    def test_demo(self):
        out = evaluate(self.s)
        self.assertFalse(out["deletion_authorized"])
        self.assertEqual(out["mode"], "dry_run_only")
        self.assertEqual([d["status"] for d in out["decisions"]],
                         ["eligible_preview", "held", "retain", "unknown"])

    def test_cutoff_exact(self):
        d = self.first()
        self.assertEqual(d["cutoff_at"], self.s["as_of"])
        self.assertEqual(d["version"], "v2")

    def test_time_before_cutoff(self):
        self.s["records"][0]["anchor_at"] = "2026-12-02T00:00:01Z"
        self.assertEqual(self.first()["status"], "retain")

    def test_hold_overrides_unknown_coverage(self):
        self.s["holds"][0]["record_id"] = "R1"
        self.s["hold_coverage"] = []
        self.assertEqual(self.first()["status"], "held")

    def test_hold_overrides_no_policy_missing_anchor(self):
        self.s["holds"][0]["record_id"] = "R1"
        self.s["records"][0]["anchor_at"] = None
        self.s["policies"] = []
        self.assertEqual(self.first()["status"], "held")

    def test_hold_end_exclusive(self):
        self.s["holds"][0].update(record_id="R1", effective_until=self.s["as_of"])
        self.assertEqual(self.first()["status"], "eligible_preview")

    def test_hold_start_inclusive(self):
        self.s["holds"][0].update(record_id="R1", effective_from=self.s["as_of"])
        self.assertEqual(self.first()["status"], "held")

    def test_future_hold(self):
        self.s["holds"][0].update(record_id="R1", effective_from="2027-01-02T00:00:00Z")
        self.assertEqual(self.first()["status"], "eligible_preview")

    def test_stale_coverage(self):
        self.s["hold_coverage"][0]["snapshot_at"] = "2026-12-31T23:59:59Z"
        self.assertEqual(self.first()["status"], "unknown")

    def test_incomplete_coverage(self):
        self.s["hold_coverage"][0]["complete"] = False
        self.assertEqual(self.first()["status"], "unknown")

    def test_no_coverage(self):
        self.s["hold_coverage"] = []
        self.assertEqual(self.first()["status"], "unknown")

    def test_missing_policy(self):
        self.s["policies"] = []
        self.assertEqual(self.first()["reason"], "no_effective_policy")

    def test_policy_gap(self):
        self.s["policies"][1]["effective_from"] = "2027-01-02T00:00:00Z"
        self.assertEqual(self.first()["reason"], "no_effective_policy")

    def test_missing_anchor(self):
        self.s["records"][0]["anchor_at"] = None
        self.assertEqual(self.first()["reason"], "missing_anchor")

    def test_future_anchor(self):
        self.s["records"][0]["anchor_at"] = "2027-01-01T00:00:01Z"
        self.assertEqual(self.first()["reason"], "future_anchor")

    def test_zero_days(self):
        self.s["policies"][1]["retention_days"] = 0
        self.assertEqual(self.first()["status"], "eligible_preview")

    def test_future_coverage_rejected(self):
        self.s["hold_coverage"][0]["snapshot_at"] = "2027-01-02T00:00:00Z"
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_overlapping_rules_rejected(self):
        self.s["policies"][0]["effective_until"] = None
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_invalid_days(self):
        for days in (-1, True, 1.5, "30", 365251):
            with self.subTest(days=days):
                self.s["policies"][1]["retention_days"] = days
                with self.assertRaises(ValueError):
                    evaluate(self.s)

    def test_local_offset_rejected(self):
        self.s["as_of"] = "2027-01-01T00:00:00+00:00"
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_orphan_hold_rejected(self):
        self.s["holds"][0]["record_id"] = "unknown"
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_duplicate_records(self):
        self.s["records"].append(copy.deepcopy(self.s["records"][0]))
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_duplicate_coverage(self):
        self.s["hold_coverage"].append(copy.deepcopy(self.s["hold_coverage"][0]))
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_duplicate_rule_version(self):
        self.s["policies"][1]["version"] = "v1"
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_unknown_fields_rejected(self):
        self.s["records"][0]["name"] = "synthetic-person"
        with self.assertRaises(ValueError):
            evaluate(self.s)

    def test_no_mutation(self):
        original = copy.deepcopy(self.s)
        self.assertEqual(evaluate(self.s), evaluate(self.s))
        self.assertEqual(self.s, original)

    def test_cli_demo(self):
        result = subprocess.run([sys.executable, "-m", "retentionclock", str(FIXTURE)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), evaluate(self.s))

    def test_cli_duplicate_key_redacted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            path.write_text('{"private-key":"not-to-echo","private-key":0}')
            result = subprocess.run([sys.executable, "-m", "retentionclock", str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
            self.assertNotIn("private-key", result.stderr)


if __name__ == "__main__":
    unittest.main()
