"""Check actual Job and task execution against independent scenario expectations."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cad_reference_ci.jobs import resolve, execute_task
import importlib.util

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("scenario", ROOT / "_local_root/tools/scenario.py")
scenario = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenario)


class ScenarioTests(unittest.TestCase):
    def test_actual_scenario_jobs(self):
        for name in ("success", "failure", "skipped", "parallel"):
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                data = scenario.load(ROOT, name)
                job = resolve(ROOT, "minimal", name, data["job"]["tasks"])
                import json
                plan = out / "job.json"
                plan.write_text(json.dumps(job))
                for task in job["tasks"]:
                    result = out / "results" / task["id"] / "task-result.json"
                    code = execute_task(ROOT, job, task["id"], result)
                    self.assertEqual(1 if data["expected"]["tasks"][task["id"]] == "failure" else 0, code)
                scenario.verify(ROOT, name, plan, out / "results")

    def test_cancel_plan_without_waiting(self):
        data = scenario.load(ROOT, "cancel")
        job = resolve(ROOT, "minimal", "cancel", data["job"]["tasks"])
        self.assertEqual("test_wait.py", job["tasks"][0]["test"])
        self.assertEqual("cancelled", data["expected"]["conclusion"])
