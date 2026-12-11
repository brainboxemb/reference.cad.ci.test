"""Check plans and results from the four installed standalone consumers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StandaloneProjects(unittest.TestCase):
    def test_verified_empty_paths_select_no_standalone_project(self):
        for name in ("lib", "tool"):
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                root = (Path("fixtures") / name / "root").resolve()
                output = Path(tmp) / "empty-plan.json"
                env = dict(os.environ, PYTHONPATH=str(root / "modules/ci/src"))
                result = subprocess.check_output(
                    [sys.executable, "-m", "cad_reference_ci.ci", "--projects",
                     "--scope", "exp", "--evidence", str(output), "--changed"],
                    cwd=root, env=env, text=True,
                )
                self.assertEqual({"selected": [], "failed": []}, json.loads(result))
                evidence = json.loads(output.read_text())
                self.assertEqual([], evidence["changed_paths"])
                self.assertEqual({"include": [], "without_host_tests": []}, evidence["plan"])
                self.assertEqual([
                    {"subject": "project:default", "selected": False,
                     "reason": "ROOT_UNCHANGED"},
                ], evidence["decisions"])
                self.assertFalse((root / "build/exp").exists())

    def test_local_configuration_and_outputs(self):
        for name, profile, reason in (
                ("lib", "library", "HOST_TESTS_SELECTED"),
                ("tool", "tool", "HOST_TESTS_SELECTED"),
                ("cad", "catalog", "HOST_TESTS_NOT_CONFIGURED"),
                ("minimal", "library", "HOST_TEST_TASK_NOT_SELECTED")):
            with self.subTest(fixture=name):
                root = Path("fixtures") / name / "root"
                build = root / "build"
                plan = json.loads((build / "host-plan.json").read_text())
                sha = os.environ["EXPECTED_SOURCE_SHA"]
                self.assertEqual(sha, plan["source_sha"])
                self.assertEqual([{"id": "default", "path": ".", "profile": profile}],
                                 plan["effective_configuration"]["projects"])
                selected = reason == "HOST_TESTS_SELECTED"
                self.assertEqual(
                    {"include": [{"project": "default"}] if selected else [],
                     "without_host_tests": [] if selected else ["default"]},
                    plan["plan"])
                self.assertEqual([
                    {"subject": "project:default", "selected": True, "reason": "FULL_REQUESTED"},
                    {"subject": "project:default:host-tests", "selected": selected, "reason": reason},
                ], plan["decisions"])
                expected_files = {"host-plan.json"}
                if selected:
                    expected_files.add("test/host-tests.json")
                    result = json.loads((build / "test/host-tests.json").read_text())
                    self.assertEqual(("default", profile, "test", "passed", sha),
                                     tuple(result[key] for key in
                                           ("project", "profile", "scope", "status", "source_sha")))
                self.assertEqual(expected_files, {p.relative_to(build).as_posix()
                                                  for p in build.rglob("*") if p.is_file()})
