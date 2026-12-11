"""Verify the installed project runner and its independent output directories."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import ci, runner


class ProjectEvidence(unittest.TestCase):
    def assert_results(self, scope, expected):
        root = Path("build") / scope
        self.assertEqual(set(expected), {p.name for p in root.iterdir()})
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(os.environ["EXPECTED_SOURCE_SHA"], sha)
        for project, status in expected.items():
            with self.subTest(scope=scope, project=project):
                result = json.loads((root / project / "host-tests.json").read_text())
                self.assertEqual((project, scope, "host-tests", status, sha),
                                 tuple(result[key] for key in
                                       ("project", "scope", "check", "status", "source_sha")))
                self.assertGreaterEqual(result["elapsed_seconds"], 0)

    def test_full_real_project_results(self):
        self.assert_results("test", {"lib": "passed", "tool": "passed"})
        self.assertFalse(Path("build/dev").exists())
        self.assertFalse(Path("build/exp").exists())

    def test_focused_selection(self):
        self.assertFalse(Path("build/dev").exists())
        self.addCleanup(shutil.rmtree, Path("build/dev"), ignore_errors=True)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(runner, "execute_python_tests", autospec=True) as process:
            plan_path = Path(tmp) / "focused.json"
            result = ci.run_projects(Path("."), "dev", plan_path,
                                     ["fixtures/lib/root/src/fixture_library.py"])
            self.assertEqual({"selected": ["lib"], "failed": []}, result)
            process.assert_called_once_with(Path("fixtures/lib/root/src").resolve(),
                                            Path("fixtures/lib/root/tests").resolve(),
                                            cwd=Path("fixtures/lib/root").resolve())
            self.assertEqual({"include": [{"project": "lib"}], "without_host_tests": []},
                             json.loads(plan_path.read_text())["plan"])
        self.assert_results("dev", {"lib": "passed"})

    def test_failed_project_does_not_skip_other_project(self):
        root = Path("build/exp")
        self.assertFalse(root.exists())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        previous = {p: p.read_bytes() for p in Path("build/test").rglob("host-tests.json")}
        for failure in (subprocess.CalledProcessError(1, ["python"]), FileNotFoundError("python")):
            with self.subTest(failure=type(failure).__name__), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(runner, "execute_python_tests", autospec=True,
                                 side_effect=[failure, None]) as process:
                plan_path = Path(tmp) / "failure.json"
                with patch("sys.argv", ["ci", "--projects", "--scope", "exp", "--evidence", str(plan_path)]):
                    self.assertEqual(1, ci.main())
                self.assertEqual(["lib", "tool"],
                                 [call.kwargs["cwd"].parent.name for call in process.call_args_list])
                self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                                 json.loads(plan_path.read_text())["plan"]["include"])
                self.assert_results("exp", {"lib": "failed", "tool": "passed"})
                shutil.rmtree(root)
        self.assertEqual(previous, {p: p.read_bytes() for p in previous})
