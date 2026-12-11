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
    def test_ordered_mock_responses_through_ci_runner(self):
        data = scenario.load(ROOT, "sequence")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sequence"
            result = scenario.execute_scenario(ROOT, "sequence", out)
            self.assertEqual(data["expected"]["conclusion"], result["conclusion"])
            scenario.verify(ROOT, "sequence", out / "job.json", out / "results")
            actual = [json.loads((out / "results" / ident / "task-result.json").read_text())["exit_code"]
                      for ident in ("first", "omitted", "second", "third")]
            self.assertEqual([0, 0, 0, 1], actual)

    def test_process_start_error_does_not_skip_following_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "process_error"
            result = scenario.execute_scenario(ROOT, "process_error", out)
            self.assertEqual("failure", result["conclusion"])
            scenario.verify(ROOT, "process_error", out / "job.json", out / "results")
            actual = [json.loads((out / "results" / ident / "task-result.json").read_text())["exit_code"]
                      for ident in ("first", "second", "third")]
            self.assertEqual([0, 1, 0], actual)

    def test_no_task_registry(self):
        self.assertFalse((CONSUMER / "tasks.yml").exists())
        data = scenario.load(ROOT, "success")
        job = resolve(CONSUMER, "minimal", "registry_free", data["job"]["tasks"])
        self.assertEqual({"ci.yml", "build.yml"}, set(job["configuration"]))
        self.assertEqual("test_consumer.py", job["tasks"][0]["test"])

    def test_identical_job_can_succeed_or_fail_only_by_mocked_root_input(self):
        success = scenario.load(ROOT, "success")
        failure = scenario.load(ROOT, "failure")
        self.assertEqual(success["job"], failure["job"])
        job = resolve(CONSUMER, "minimal", "same_job", success["job"]["tasks"])
        original = os.environ.get("MINIMAL_ROOT_BEHAVIOUR")
        with tempfile.TemporaryDirectory() as tmp:
            for data, expected in ((success, "success"), (failure, "failure"), (success, "success")):
                with self.subTest(expected=expected), tempfile.TemporaryDirectory(dir=tmp) as out:
                    with scenario.root_behaviour(data):
                        result = execute_job(CONSUMER, job, Path(out) / "results")
                    self.assertEqual(original, os.environ.get("MINIMAL_ROOT_BEHAVIOUR"))
                    self.assertEqual(expected, result["conclusion"])
                    receipt = json.loads((Path(out) / "results/check/task-result.json").read_text())
                    self.assertEqual(job["plan_sha256"], receipt["plan_sha256"])
                    self.assertEqual(0 if expected == "success" else 1, receipt["exit_code"])

    def test_cancel_plan_without_waiting(self):
        data = scenario.load(ROOT, "cancel")
        job = resolve(CONSUMER, "minimal", "cancel", data["job"]["tasks"])
        self.assertEqual("test_consumer.py", job["tasks"][0]["test"])
        self.assertEqual("cancelled", data["expected"]["conclusion"])
        self.assertEqual(90, data["root"]["behaviour"]["consumer"]["delay_seconds"])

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
