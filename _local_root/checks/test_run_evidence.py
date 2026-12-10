"""Check a known completed GitHub run using independent observed expectations."""
import hashlib
import json
import os
import subprocess
from pathlib import Path
import unittest

from run_observation import observed_context, observed_pr


class RunEvidenceAcceptance(unittest.TestCase):
    def setUp(self):
        self.names = {p.name: p for p in Path("log").iterdir()}
        self.success_name = f"20261210T135151Z_0032s_{observed_context(48561022293)}_ci_48561022293_a1"
        self.failure_name = f"20261210T141648Z_0029s_{observed_context(48565843920)}_ci_48565843920_a1"
        self.assertEqual({self.success_name, self.failure_name}, set(self.names))
        self.root = self.names[self.success_name]
        self.manifest = json.loads((self.root / "manifest.json").read_text())
        self.timing = json.loads((self.root / "timing.json").read_text())
        self.results = json.loads((self.root / "results.json").read_text())

    def test_exact_attempt_name_and_identity(self):
        self.assertEqual(self.success_name, self.root.name)
        self.assertEqual(self.root.name, self.manifest["display_name"])
        self.assertEqual(48561022293, self.manifest["run_id"])
        self.assertEqual(1, self.manifest["attempt"])
        pr = observed_pr(48561022293)
        self.assertEqual(observed_context(48561022293), self.manifest["context"])
        self.assertIsNone(self.manifest["base_ref"])
        self.assertIsNone(self.manifest["base_sha"])
        if pr is None:
            self.assertIsNone(self.manifest["pr_number"])
            self.assertIsNone(self.manifest["pr_association"])
        else:
            self.assertEqual(4, self.manifest["pr_number"])
            association = self.manifest["pr_association"]
            self.assertEqual("current_github_run_pr_association", association["basis"])
            self.assertEqual(pr["number"], association["number"])
            self.assertEqual(pr["base"]["ref"], association["base_ref"])
            self.assertEqual(pr["base"]["sha"], association["base_sha"])
            self.assertEqual(pr["head"]["sha"], association["head_sha"])
            self.assertFalse(association["head_matches_attempt"])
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

    def test_failed_run_has_own_record_and_preserves_success(self):
        failed = self.names[self.failure_name]
        manifest = json.loads((failed / "manifest.json").read_text())
        timing = json.loads((failed / "timing.json").read_text())
        results = json.loads((failed / "results.json").read_text())
        self.assertEqual("failure", manifest["conclusion"])
        self.assertEqual(48565843920, manifest["run_id"])
        self.assertEqual(1, manifest["attempt"])
        self.assertEqual(29, timing["wall_seconds"])
        self.assertEqual(53, timing["job_sum_seconds"])
        self.assertEqual(5, timing["jobs_total_observed"])
        self.assertEqual(1, sum(row["conclusion"] == "failure" for row in results["jobs"]))
        self.assertEqual(4, sum(row["conclusion"] == "success" for row in results["jobs"]))
        self.assertEqual("success", self.manifest["conclusion"])
        self.assertTrue(results["raw_logs"]["observed"])
        self.assertFalse(results["raw_logs"]["retained"])

    def test_current_producer_receipt_has_original_event_and_config(self):
        receipt = json.loads(Path("log-producer/receipt.json").read_text())
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        self.assertEqual(int(os.environ["GITHUB_RUN_ID"]), receipt["run_id"])
        self.assertEqual(int(os.environ["GITHUB_RUN_ATTEMPT"]), receipt["attempt"])
        self.assertEqual(sha, receipt["checkout_sha"])
        self.assertEqual(tree, receipt["checkout_tree"])
        self.assertEqual(os.environ["GITHUB_SHA"], receipt["event_sha"])
        self.assertEqual(os.environ["GITHUB_WORKFLOW_SHA"], receipt["workflow_sha"])
        if receipt["event"] == "pull_request":
            self.assertEqual(event["number"], receipt["pr"]["number"])
            self.assertEqual(event["pull_request"]["head"]["sha"], receipt["pr"]["head_sha"])
            self.assertEqual(event["pull_request"]["base"]["sha"], receipt["pr"]["base_sha"])
            self.assertEqual("pr-head", receipt["checkout_basis"])
        data = Path("ci.yml").read_bytes()
        self.assertEqual([{"path": "ci.yml", "source_sha": sha, "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()}],
                         receipt["requested_configuration"])
        self.assertIsNone(receipt["effective_configuration"])

    def test_prior_receipt_ingested_with_exact_artifact_identity(self):
        names = list(Path("log-receipt").iterdir())
        self.assertEqual(1, len(names))
        root = names[0]
        manifest = json.loads((root / "manifest.json").read_text())
        self.assertEqual(48567098093, manifest["run_id"])
        self.assertEqual("producer-reported", manifest["producer_receipt"]["availability"])
        producer = json.loads((root / "producer-receipt.json").read_text())
        self.assertEqual("producer-reported-not-qualification", producer["trust"])
        self.assertEqual(16416505259, producer["artifact"]["id"])
        self.assertEqual("sha256:2e635fcccd8cb5ee16d2bf2315f21c2af8f732eae294fd21496b23288a06eb27",
                         producer["artifact"]["digest"])
        row = producer["receipt"]
        self.assertEqual("5a12a064b9c9d007461bd664a2f64b98d8d63ce6", row["checkout_sha"])
        self.assertEqual(4, row["pr"]["number"])
        self.assertEqual("fb0277124149bf78920858d67ed246ca6f4187f5", row["pr"]["base_sha"])
        config = json.loads((root / "configuration.json").read_text())
        self.assertEqual(row["requested_configuration"], config["requested"])
        self.assertEqual("ci.yml", config["requested"][0]["path"])
        self.assertIsNone(config["effective"])
        self.assertIsNone(manifest["base_sha"])
        self.assertIsNone(manifest["tested_tree"])
        self.assertEqual("partial", manifest["completeness"])
        self.assertIn("effective-configuration", manifest["missing"])

    def test_actual_prior_plan_combined_with_original_event(self):
        names = list(Path("log-plan").iterdir())
        self.assertEqual(1, len(names))
        root = names[0]
        manifest = json.loads((root / "manifest.json").read_text())
        self.assertEqual(48569491099, manifest["run_id"])
        self.assertEqual("producer-reported", manifest["host_plan"]["availability"])
        self.assertEqual("producer-reported", manifest["producer_receipt"]["availability"])
        self.assertEqual("partial", manifest["completeness"])
        plan = json.loads((root / "plan.json").read_text())
        self.assertEqual(16415164043, plan["artifact"]["id"])
        self.assertEqual("sha256:4afb4696403c0fcccf7a5c1d0ffa266e4322b05747ae8ec15e6f449ed5f86648",
                         plan["artifact"]["digest"])
        self.assertEqual("e7caf8975f06c1b1ce8986af3406e0168eb055d9", plan["source_sha"])
        expected = {"include": [{"project": "lib"}, {"project": "tool"}],
                    "without_host_tests": ["cad"]}
        self.assertEqual(expected, plan["plan"])
        decisions = json.loads((root / "decisions.json").read_text())["decisions"]
        self.assertEqual(6, len(decisions))
        self.assertIn({"subject": "project:cad:host-tests", "selected": False,
                       "reason": "HOST_TESTS_NOT_CONFIGURED"}, decisions)
        configuration = json.loads((root / "configuration.json").read_text())
        self.assertEqual("ci.yml", configuration["requested"][0]["path"])
        self.assertEqual("build", configuration["effective"]["host-checks"]["build_root"])
        self.assertEqual(["cad", "lib", "tool"],
            [p["id"] for p in configuration["effective"]["host-checks"]["projects"]])
        timing = json.loads((root / "timing.json").read_text())
        self.assertGreaterEqual(timing["host_planning"]["elapsed_seconds"], 0)
        self.assertEqual("producer-monotonic", timing["host_planning"]["basis"])
        self.assertIn("full-repository-plan", manifest["missing"])
        self.assertIn("producer-results", manifest["missing"])
        self.assertNotIn("plan", manifest["missing"])
