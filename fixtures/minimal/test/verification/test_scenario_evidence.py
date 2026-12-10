"""Verify the actual completed Scenario CI run, not reconstructed fixture bytes."""
import hashlib
import json
import os
from pathlib import Path
import unittest


class ScenarioEvidence(unittest.TestCase):
    def setUp(self):
        folders = list(Path("scenario-log").iterdir())
        self.assertEqual(1, len(folders))
        self.folder = folders[0]
        self.manifest = self.read("manifest.json")

    def read(self, name):
        return json.loads((self.folder / name).read_text())

    def test_exact_completed_scenario_identity(self):
        m = self.manifest
        self.assertEqual((48595667938, 1), (m["run_id"], m["attempt"]))
        self.assertEqual("db08d54f7768d1bc1c239dd8f834adff928f924d", m["head_sha"])
        self.assertEqual(".github/workflows/scenario.yml", m["workflow_path"])
        self.assertEqual("success", m["conclusion"])
        self.assertEqual("read-only-job-diagnostics", m["publication_profile"])
        self.assertEqual(os.environ["COLLECTOR_SHA"], m["collector_revision"])
        self.assertEqual(16429076348, m["job_plan"]["artifact_id"])
        self.assertEqual("producer-reported", m["job_plan"]["availability"])
        for row in m["files"]:
            data = (self.folder / row["path"]).read_bytes()
            self.assertEqual(len(data), row["size"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_job_configuration_and_decisions(self):
        plan = self.read("plan.json")
        job = plan["job"]
        self.assertEqual("skipped", job["id"])
        self.assertEqual("minimal", job["project"])
        self.assertEqual("9531d5f8f0a6e766a10dd5402eb26d1b9ba1eef1", plan["reference"]["reference_sha"])
        self.assertEqual("sha256:4ea44f79f8785227e491a94249b218bc88f0a78570329e7802e561544d2b2ed5",
                         plan["artifact"]["digest"])
        self.assertEqual({"scheduler": "github-matrix", "fail_fast": False}, job["execution"])
        self.assertEqual({"ci.yml", "roots/minimal/ci.yml", "roots/minimal/build.yml",
                          "roots/minimal/tasks.yml"}, set(job["configuration"]))
        self.assertEqual(job["configuration"],
                         self.read("configuration.json")["effective"]["job_configuration_hashes"])
        self.assertEqual([{"task_id": "pass", "selected": True, "reason": "REQUESTED"},
                          {"task_id": "omit", "selected": False, "reason": "NOT_REQUESTED"}],
                         self.read("decisions.json")["decisions"])

    def test_actual_execution_and_skip_are_separate_from_job_conclusion(self):
        results = self.read("results.json")
        self.assertEqual("success", results["github_conclusion"])
        self.assertEqual(4, len(results["jobs"]))
        tasks = {r["task_id"]: r for r in results["producer_results"]["tasks"]}
        self.assertEqual({"pass", "omit"}, set(tasks))
        for ident, expected, github_id, artifact_id in (
            ("pass", "success", 149327616663, 16428262910),
            ("omit", "skipped", 149327616678, 16429486518),
        ):
            row = tasks[ident]
            self.assertEqual("producer-reported", row["availability"])
            self.assertEqual(expected, row["receipt"]["status"])
            self.assertEqual(artifact_id, row["artifact"]["id"])
            self.assertEqual({"job_id": github_id, "conclusion": "success",
                              "execution": expected,
                              "skip_record": "success" if ident == "omit" else "skipped"},
                             row["github"])
        spans = self.read("timing.json")["task_spans"]
        self.assertEqual(["pass", "omit"], [r["task_id"] for r in spans])
        self.assertTrue(all(r["elapsed_seconds"] >= 0 for r in spans))
        self.assertIn("independent-job-result-verification", self.manifest["missing"])
        self.assertNotIn("producer-results", self.manifest["missing"])


class FailedParallelEvidence(unittest.TestCase):
    def test_failure_retains_all_parallel_task_results(self):
        folders = list(Path("scenario-log-failure").iterdir())
        self.assertEqual(1, len(folders))
        root = folders[0]
        read = lambda name: json.loads((root / name).read_text())
        m = read("manifest.json")
        self.assertEqual((48596796629, 1), (m["run_id"], m["attempt"]))
        self.assertEqual("6e5a3e0994d88cc470088804eab40bee4bdcc81e", m["head_sha"])
        self.assertEqual("failure", m["conclusion"])
        self.assertEqual(16429697473, m["job_plan"]["artifact_id"])
        plan = read("plan.json")
        self.assertEqual("parallel", plan["job"]["id"])
        self.assertEqual("dc7865125476df0e7bbd76080af67b671e8183d3", plan["reference"]["reference_sha"])
        results = read("results.json")
        self.assertEqual("failure", results["github_conclusion"])
        self.assertEqual(5, len(results["jobs"]))
        tasks = {r["task_id"]: r for r in results["producer_results"]["tasks"]}
        self.assertEqual({"pass_a", "fail_b", "pass_c"}, set(tasks))
        for ident, expected, github_id, artifact_id in (
            ("pass_a", "success", 149331720655, 16428462592),
            ("fail_b", "failure", 149331720680, 16429632649),
            ("pass_c", "success", 149331720777, 16429707487),
        ):
            row = tasks[ident]
            self.assertEqual(expected, row["receipt"]["status"])
            self.assertEqual(expected, row["github"]["execution"])
            self.assertEqual(expected, row["github"]["conclusion"])
            self.assertEqual(github_id, row["github"]["job_id"])
            self.assertEqual(artifact_id, row["artifact"]["id"])
        timing = read("timing.json")
        self.assertEqual(3, len(timing["task_spans"]))
        observed = {row["id"]: row for row in timing["jobs"]}
        # Both other tasks were running when the deliberately failing task ran.
        fail = observed[149331720680]
        for ident in (149331720655, 149331720777):
            row = observed[ident]
            self.assertLess(row["started_at"], fail["completed_at"])
            self.assertGreater(row["completed_at"], fail["started_at"])
        self.assertEqual("success", observed[149332025672]["conclusion"])


class SingleRunnerBaselineEvidence(unittest.TestCase):
    def test_grouped_suite_and_performance_baseline(self):
        folders = list(Path("scenario-log-baseline").iterdir())
        self.assertEqual(1, len(folders))
        root = folders[0]
        read = lambda name: json.loads((root / name).read_text())
        m = read("manifest.json")
        self.assertEqual((48598925587, 1), (m["run_id"], m["attempt"]))
        self.assertEqual("7823c77087e71ab4a98924ee6d3a5a228a9438d1", m["head_sha"])
        self.assertEqual("success", m["conclusion"])
        self.assertEqual(16431085170, m["job_plan"]["artifact_id"])
        timing = read("timing.json")
        self.assertEqual(14, timing["wall_seconds"])
        self.assertEqual(1, timing["jobs_total_observed"])
        self.assertAlmostEqual(0.628, timing["suite"]["elapsed_seconds"], places=3)
        self.assertEqual(7, len(timing["task_spans"]))
        outcomes = read("results.json")["producer_results"]["scenarios"]
        self.assertEqual(["success", "failure", "skipped", "parallel"], [r["scenario"] for r in outcomes])
        self.assertEqual(["success", "failure", "success", "failure"], [r["conclusion"] for r in outcomes])
        self.assertEqual(["success", "skipped"], [t["status"] for t in outcomes[2]["tasks"]])
        self.assertEqual(["success", "failure", "success"], [t["status"] for t in outcomes[3]["tasks"]])
        self.assertEqual(1, len(read("results.json")["jobs"]))
