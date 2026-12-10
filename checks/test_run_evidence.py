"""Check a known completed GitHub run using independent observed expectations."""
import hashlib
import json
import os
from pathlib import Path
import unittest


class RunEvidenceAcceptance(unittest.TestCase):
    def setUp(self):
        names = list(Path("log").iterdir())
        self.assertEqual(1, len(names))
        self.root = names[0]
        self.manifest = json.loads((self.root / "manifest.json").read_text())
        self.timing = json.loads((self.root / "timing.json").read_text())
        self.results = json.loads((self.root / "results.json").read_text())

    def test_exact_attempt_name_and_identity(self):
        self.assertEqual("20261210T135151Z_0032s_pr_4_ci_48561022293_a1", self.root.name)
        self.assertEqual(self.root.name, self.manifest["display_name"])
        self.assertEqual(48561022293, self.manifest["run_id"])
        self.assertEqual(1, self.manifest["attempt"])
        self.assertEqual(4, self.manifest["pr_number"])
        self.assertEqual("dev", self.manifest["pr_association"]["base_ref"])
        self.assertIsNone(self.manifest["base_ref"])
        self.assertIsNone(self.manifest["base_sha"])
        self.assertFalse(self.manifest["pr_association"]["head_matches_attempt"])
        self.assertEqual("32b28f54fa104e9faaadc6363e90c393aae8e97f", self.manifest["head_sha"])
        self.assertEqual(os.environ["COLLECTOR_SHA"], self.manifest["collector_revision"])
        self.assertEqual("success", self.manifest["conclusion"])

    def test_observed_job_timings_and_partial_evidence(self):
        self.assertEqual(32, self.timing["wall_seconds"])
        self.assertEqual("completed_attempt_updated_at_proxy", self.timing["wall_basis"])
        self.assertEqual(4, self.timing["jobs_total_observed"])
        self.assertEqual(48, self.timing["job_sum_seconds"])
        self.assertTrue(self.results["jobs_inventory_complete"])
        self.assertEqual("partial", self.manifest["completeness"])
        self.assertIn("producer-results", self.manifest["missing"])
        self.assertEqual("not-collected", json.loads(
            (self.root / "configuration.json").read_text())["availability"])

    def test_archive_inventory_and_raw_log_observation(self):
        actual = {p.name for p in self.root.iterdir()} - {"manifest.json"}
        self.assertEqual(actual, {row["path"] for row in self.manifest["files"]})
        for row in self.manifest["files"]:
            content = (self.root / row["path"]).read_bytes()
            self.assertEqual(row["sha256"], hashlib.sha256(content).hexdigest())
            self.assertEqual(row["size"], len(content))
        raw = self.results["raw_logs"]
        self.assertFalse(raw["retained"])
        self.assertTrue(raw["observed"], raw.get("reason"))
        self.assertGreater(raw["size"], 0)
        self.assertEqual(64, len(raw["sha256"]))
