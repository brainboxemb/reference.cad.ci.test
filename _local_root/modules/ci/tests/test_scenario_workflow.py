"""Prevent runner fragmentation and workflow-embedded execution logic."""
from pathlib import Path
import unittest

import yaml


class ScenarioWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.data = yaml.load(Path(".github/workflows/scenario.yml").read_text(),
                              Loader=yaml.BaseLoader)

    def test_one_runner_for_all_baseline_scenarios(self):
        self.assertEqual({"workflow_dispatch"}, set(self.data["on"]))
        self.assertEqual(["baseline", "success", "failure", "skipped", "parallel", "cancel"],
                         self.data["on"]["workflow_dispatch"]["inputs"]["scenario"]["options"])
        self.assertEqual("baseline", self.data["on"]["workflow_dispatch"]["inputs"]["scenario"]["default"])
        self.assertEqual({"contents": "read"}, self.data["permissions"])
        self.assertEqual({"scenarios"}, set(self.data["jobs"]))
        job = self.data["jobs"]["scenarios"]
        for key in ("permissions", "needs", "strategy"):
            self.assertNotIn(key, job)
        self.assertEqual("fixtures/minimal/root/modules/ci/src:_local_root/modules/ci/src", job["env"]["PYTHONPATH"])
        steps = job["steps"]
        install = [i for i, step in enumerate(steps) if "install-fixtures" in step.get("run", "")]
        suite = [i for i, step in enumerate(steps) if "scenario.py" in step.get("run", "")]
        self.assertEqual(1, len(install))
        self.assertEqual(1, len(suite))
        self.assertLess(install[0], suite[0])
        self.assertEqual(1, sum(s.get("uses", "").startswith("actions/setup-python@") for s in steps))
        self.assertEqual(1, sum("pip install" in s.get("run", "") for s in steps))
        self.assertEqual(1, sum("scenario.py" in s.get("run", "") for s in steps))
        self.assertEqual(1, sum("upload-artifact" in s.get("uses", "") for s in steps))
        self.assertFalse(any("download-artifact" in s.get("uses", "") for s in steps))
        for step in steps:
            self.assertNotIn("continue-on-error", step)
            command = step.get("run", "")
            self.assertNotIn("\n", command)
            self.assertNotIn("python -c", command)
            self.assertNotIn("<<", command)
