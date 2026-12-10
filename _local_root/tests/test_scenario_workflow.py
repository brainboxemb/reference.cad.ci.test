"""Verify the actual scenario workflow scheduling and permission boundaries."""
from pathlib import Path
import unittest

import yaml


class ScenarioWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.data = yaml.load(Path(".github/workflows/scenario.yml").read_text(),
                              Loader=yaml.BaseLoader)

    def test_scenario_preview_and_manual_dispatch(self):
        self.assertIn("pull_request", self.data["on"])
        self.assertEqual(["success", "failure", "skipped", "parallel", "cancel"],
                         self.data["on"]["workflow_dispatch"]["inputs"]["scenario"]["options"])
        self.assertEqual({"contents": "read"}, self.data["permissions"])
        self.assertEqual({"plan", "tasks", "verify"}, set(self.data["jobs"]))
        for job in self.data["jobs"].values():
            self.assertNotIn("permissions", job)
            self.assertFalse(any("continue-on-error" in step for step in job["steps"]))

    def test_parallel_tasks_use_exact_plan_and_reference(self):
        jobs = self.data["jobs"]
        worker = jobs["tasks"]
        self.assertEqual("false", worker["strategy"]["fail-fast"])
        self.assertEqual("${{ fromJSON(needs.plan.outputs.matrix) }}", worker["strategy"]["matrix"])
        self.assertEqual("plan", worker["needs"])
        reference = [s for s in worker["steps"] if s.get("with", {}).get("repository") == "brainboxemb/reference.cad.ci"]
        self.assertEqual(1, len(reference))
        self.assertEqual("${{ needs.plan.outputs.sha }}", reference[0]["with"]["ref"])
        self.assertTrue(any("github.run_attempt" in s.get("with", {}).get("name", "")
                            for s in worker["steps"] if "upload-artifact" in s.get("uses", "")))
        self.assertIn("!cancelled()", jobs["verify"]["if"])
