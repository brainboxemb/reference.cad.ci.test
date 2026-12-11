"""Guard the single-runner independent acceptance baseline."""
from pathlib import Path
import unittest

import yaml


class AcceptanceWorkflowTests(unittest.TestCase):
    def test_local_infrastructure_module_boundaries(self):
        local = Path("_local_root")
        for name in ("tools", "checks", "tests"):
            self.assertFalse((local / name).exists())
        self.assertTrue((local / "modules/ci/src").is_dir())
        self.assertTrue((local / "modules/ci/tests").is_dir())
        self.assertTrue((local / "modules/run-evidence/tests").is_dir())
        self.assertFalse((local / "modules/run-evidence/src").exists())

    def test_one_runner_and_one_reference_checkout(self):
        workflow = yaml.load(Path(".github/workflows/ci.yml").read_text(),
                             Loader=yaml.BaseLoader)
        self.assertEqual({"contents": "read"}, workflow["permissions"])
        self.assertEqual({"acceptance"}, set(workflow["jobs"]))
        job = workflow["jobs"]["acceptance"]
        self.assertNotIn("strategy", job)
        self.assertNotIn("needs", job)
        steps = job["steps"]
        checkouts = [s for s in steps if s.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(2, len(checkouts))
        self.assertEqual("0", checkouts[0]["with"]["fetch-depth"])
        self.assertEqual(1, sum(s.get("with", {}).get("repository") ==
                                "brainboxemb/reference.cad.ci" for s in checkouts))
        self.assertEqual(1, sum(s.get("uses", "").startswith("actions/setup-python@") for s in steps))
        self.assertEqual(1, sum("pip install" in s.get("run", "") for s in steps))
        self.assertEqual(1, sum(s.get("run") == "python _local_root/modules/ci/src/ci.py" for s in steps))
        self.assertFalse(any("download-artifact" in s.get("uses", "") for s in steps))
        self.assertEqual(1, sum(s.get("with", {}).get("path") == "scenario-output/"
                                for s in steps))
        manual = yaml.load(Path(".github/workflows/scenario.yml").read_text(),
                           Loader=yaml.BaseLoader)
        self.assertEqual({"workflow_dispatch"}, set(manual["on"]))
        for step in steps:
            self.assertNotIn("continue-on-error", step)
            self.assertNotIn("\n", step.get("run", ""))
            self.assertNotIn("python -c", step.get("run", ""))
