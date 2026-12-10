"""Check actual Job and task execution against independent scenario expectations."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cad_reference_ci.jobs as jobs
from cad_reference_ci.jobs import resolve, execute_job
import importlib.util

ROOT = Path(__file__).resolve().parents[4]
CONSUMER = ROOT / "fixtures/minimal/root"
spec = importlib.util.spec_from_file_location("scenario", ROOT / "fixtures/minimal/test/scenario.py")
scenario = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenario)


class ScenarioTests(unittest.TestCase):
    def test_actual_scenario_jobs(self):
        for name in ("success", "failure", "skipped", "parallel"):
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                data = scenario.load(ROOT, name)
                job = resolve(CONSUMER, "minimal", name, data["job"]["tasks"])
                import json
                plan = out / "job.json"
                plan.write_text(json.dumps(job))
                result = execute_job(CONSUMER, job, out / "results")
                self.assertEqual(data["expected"]["conclusion"], result["conclusion"])
                scenario.verify(ROOT, name, plan, out / "results")

    def test_cancel_plan_without_waiting(self):
        data = scenario.load(ROOT, "cancel")
        job = resolve(CONSUMER, "minimal", "cancel", data["job"]["tasks"])
        self.assertEqual("test_wait.py", job["tasks"][0]["test"])
        self.assertEqual("cancelled", data["expected"]["conclusion"])

    def test_installed_reference_in_each_consumer_root(self):
        self.assertTrue(Path(jobs.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        selection = json.loads((ROOT / "reference/distribution/selection.json").read_text())
        selection.pop("ci.yml")
        reference_sha = subprocess.check_output(
            ["git", "-C", str(ROOT / "reference"), "rev-parse", "HEAD"], text=True).strip()
        for fixture in ("minimal", "lib", "cad", "tool"):
            with self.subTest(fixture=fixture):
                root = ROOT / "fixtures" / fixture / "root"
                state = json.loads((root / ".reference/installed.json").read_text())
                self.assertEqual(reference_sha, state["source_sha"])
                self.assertEqual(set(selection), {row["path"] for row in state["files"]})
                for row in state["files"]:
                    self.assertEqual(row["sha256"],
                        hashlib.sha256((root / row["path"]).read_bytes()).hexdigest())
                self.assertFalse((root / "_local_root").exists())
                self.assertNotIn("ci.yml", {row["path"] for row in state["files"]})
