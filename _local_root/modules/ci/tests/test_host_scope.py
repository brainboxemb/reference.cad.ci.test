"""Verify the installed required/requested host scope on actual product fixtures."""

from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import ci, runner
from cad_reference_ci.roots import ConfigError


ROOT = Path.cwd()
BRANCH = "issue/host-scope"
LIB_CHANGE = ["fixtures/lib/root/src/fixture_library.py"]


class HostScopeAcceptance(unittest.TestCase):
    def setUp(self):
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)
        self.assertTrue(Path(ci.__file__).resolve().is_relative_to(
            ROOT / "modules/ci/src"))

    def test_actual_fixture_full_and_affected_scope(self):
        for scope, paths, expected in (
                ("full", [], ["lib", "tool"]),
                ("affected", LIB_CHANGE, ["lib"]),
                ("affected", [], []),
                ("affected", None, ["lib", "tool"]),
                ("affected", ["ci.yml"], ["lib", "tool"])):
            with self.subTest(scope=scope, paths=paths):
                result = ci.plan_host_checks(ROOT, branch=BRANCH, scope=scope,
                                             changed=paths)
                self.assertEqual(scope, result["scope"])
                self.assertEqual(paths, result["changed_paths"])
                self.assertEqual([{"project": name} for name in expected], result["include"])
                self.assertEqual(["cad", "lib", "minimal", "tool"],
                                 [row["project"] for row in result["decisions"]])
                for row in result["decisions"]:
                    required = row["project"] in expected
                    self.assertEqual(required, row["required"])
                    self.assertEqual(required, row["selected"])
                    self.assertFalse(row["requested_host_test"])
                    self.assertEqual("UNBOUND_REQUEST", row["request_status"])
                    if row["project"] in ("cad", "minimal"):
                        self.assertEqual("HOST_TESTS_DISABLED", row["reason"])
                    else:
                        reason = ("REQUIRED_FULL_SCOPE" if scope == "full" else
                                  "REQUIRED_AFFECTED_SCOPE" if required else
                                  "NOT_REQUIRED_OR_REQUESTED")
                        self.assertEqual(reason, row["reason"])

    def test_matching_request_adds_work_but_cannot_remove_required_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_consumer(Path(tmp))
            build = root / "fixtures/tool/root/build.yml"
            for branch, status, selected in (
                    (BRANCH, "MATCHED_REQUEST", True),
                    ("issue/old", "STALE_REQUEST", False),
                    (None, "UNBOUND_REQUEST", False)):
                with self.subTest(branch=branch):
                    text = "schema: 1\ntasks: [test, build]\n"
                    if branch is not None:
                        text += f"branch: {branch}\n"
                    build.write_text(text, encoding="utf-8")
                    result = ci.plan_host_checks(root, branch=BRANCH, scope="affected",
                                                 changed=LIB_CHANGE)
                    expected = ["lib", "tool"] if selected else ["lib"]
                    self.assertEqual([{"project": name} for name in expected], result["include"])
                    tool = self._decision(result, "tool")
                    self.assertEqual(status, tool["request_status"])
                    self.assertEqual(branch, tool["request_branch"])
                    self.assertFalse(tool["required"])
                    self.assertFalse(tool["affected"])
                    self.assertEqual(selected, tool["requested_host_test"])
                    self.assertEqual(selected, tool["selected"])
                    self.assertEqual("ADDITIONAL_MATCHED_REQUEST" if selected else
                                     "NOT_REQUIRED_OR_REQUESTED", tool["reason"])
            build.write_text(f"schema: 1\nbranch: {BRANCH}\ntasks: [build]\n",
                             encoding="utf-8")
            result = ci.plan_host_checks(root, branch=BRANCH, scope="full", changed=[])
            self.assertEqual([{"project": "lib"}, {"project": "tool"}], result["include"])
            self.assertEqual({
                "project": "tool", "host_tests": True, "affected": False,
                "impact_reason": "ROOT_UNCHANGED", "request_branch": BRANCH,
                "requested_tasks": ["build"], "request_status": "MATCHED_REQUEST",
                "required": True, "requested_host_test": False,
                "selected": True, "reason": "REQUIRED_FULL_SCOPE",
            }, self._decision(result, "tool"))

    def test_explicit_job_and_cad_owner_are_not_ordinary_host_checks(self):
        for name in ("minimal", "cad"):
            with self.subTest(fixture=name):
                root = ROOT / "fixtures" / name / "root"
                result = ci.plan_host_checks(root, branch=BRANCH, scope="full")
                self.assertEqual([], result["include"])
                decision = result["decisions"][0]
                self.assertEqual("default", decision["project"])
                self.assertFalse(decision["required"])
                self.assertFalse(decision["selected"])
                self.assertEqual("HOST_TESTS_DISABLED", decision["reason"])

    def test_missing_invalid_or_unusable_declaration_rejects_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_consumer(Path(tmp))
            config = root / "fixtures/tool/root/ci.yml"
            original = config.read_text(encoding="utf-8")
            for text in (original.replace("execution:\n  host_tests: true\n", ""),
                         original.replace("host_tests: true", "host_tests: 1"),
                         original.replace("  tests: tests\n", "")):
                with self.subTest(text=text):
                    config.write_text(text, encoding="utf-8")
                    with self.assertRaises(ConfigError):
                        ci.plan_host_checks(root, branch=BRANCH, scope="affected",
                                            changed=LIB_CHANGE)

    def _copy_consumer(self, destination):
        shutil.copyfile(ROOT / "ci.yml", destination / "ci.yml")
        shutil.copytree(ROOT / "fixtures", destination / "fixtures")
        return destination

    def _decision(self, result, project):
        return next(row for row in result["decisions"] if row["project"] == project)
