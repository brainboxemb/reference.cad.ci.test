"""Verify the composed consumer plan using installed CI and policy modules."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cad_model_merge_policy import policy
from cad_reference_ci import ci, runner
from cad_reference_ci.roots import ConfigError


REPOSITORY = Path(__file__).resolve().parents[4]
CONSUMER = REPOSITORY / "fixtures/minimal/root"
REPOSITORY_ID = 101
PR_REF = "refs/pull/12/merge"
LIB_PATH = "fixtures/lib/root/src/fixture_library.py"
MODULES = ["branch-cleanup", "ci", "merge-policy", "release", "run-evidence"]


class ConsumerPlanAcceptance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        shutil.copyfile(REPOSITORY / "ci.yml", self.root / "ci.yml")
        ignored = shutil.ignore_patterns("__pycache__", "build", ".reference",
                                         ".github", "site", "modules", ".git")
        for name in ("lib", "tool", "cad", "minimal"):
            relative = Path("fixtures") / name / "root"
            shutil.copytree(REPOSITORY / relative, self.root / relative, ignore=ignored)
        shutil.copytree(CONSUMER / "modules", self.root / "modules",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self._git("init", "-b", "main")
        self._git("config", "user.name", "CI Test")
        self._git("config", "user.email", "ci@example.invalid")
        self.base = self._commit("initial")
        self._git("checkout", "-b", "issue/work")
        with (self.root / LIB_PATH).open("a", encoding="utf-8") as stream:
            stream.write("\n# candidate change\n")
        self.head = self._commit("library change")
        self._git("checkout", "main")
        self._git("merge", "--no-ff", "--no-edit", self.head)
        self.merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", self.head)
        self.assertTrue(Path(ci.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        self.assertTrue(Path(policy.__file__).resolve().is_relative_to(
            CONSUMER / "modules/merge-policy/src"))
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)

    def test_temporary_draft_and_ready_select_different_required_scope(self):
        for target in ("dev", "exp"):
            with self.subTest(target=target):
                draft = self._plan(self._pr(target=target))
                self.assertEqual({"policy": "integrated", "kind": "temporary",
                                  "source": "issue/work", "target": target}, draft["route"])
                self.assertEqual("affected", draft["scope"])
                self.assertEqual("DRAFT_TEMPORARY_AFFECTED", draft["scope_reason"])
                self.assertEqual([LIB_PATH], draft["source"]["changed_paths"])
                self.assertEqual(self.head, draft["source"]["checkout_sha"])
                self.assertEqual(self.base, draft["source"]["comparison_base"])
                self.assertEqual([{"project": "lib"}], draft["host_checks"]["include"])
                self.assertEqual([{"module": name} for name in MODULES],
                                 draft["modules"]["include"])
                self.assertEqual({"UNOWNED_CHANGE"},
                                 {row["reason"] for row in draft["modules"]["decisions"]})
                ready = self._plan(self._pr(target=target, draft=False))
                self._assert_full(ready)
                self.assertEqual([LIB_PATH], ready["source"]["changed_paths"])
                self.assertEqual("temporary", ready["route"]["kind"])

    def test_promotion_is_full_even_when_draft(self):
        for source, target in (("dev", "main"), ("exp", "dev"), ("main", "dev"),
                               ("dev", "exp")):
            with self.subTest(source=source, target=target):
                result = self._plan(self._pr(source=source, target=target))
                self.assertEqual("permanent", result["route"]["kind"])
                self._assert_full(result)

    def test_permanent_push_and_manual_dispatch_are_full(self):
        for branch in ("main", "dev", "exp"):
            with self.subTest(branch=branch):
                ref = f"refs/heads/{branch}"
                push = {"repository": {"id": REPOSITORY_ID}, "ref": ref,
                        "before": self.base, "after": self.head}
                result = ci.plan_consumer(self.root, "push", push, event_sha=self.head,
                                          repository_id=REPOSITORY_ID, source_ref=ref)
                self._assert_full(result)
                self.assertEqual([LIB_PATH], result["source"]["changed_paths"])
                manual = {"repository": {"id": REPOSITORY_ID}, "ref": branch}
                result = ci.plan_consumer(self.root, "workflow_dispatch", manual,
                                          event_sha=self.head, repository_id=REPOSITORY_ID,
                                          source_ref=ref)
                self._assert_full(result)
                self.assertIsNone(result["source"]["changed_paths"])
                self.assertEqual("MANUAL_DISPATCH", result["source"]["comparison_reason"])

    def test_unavailable_draft_comparison_expands_scope(self):
        event = self._pr()
        event["pull_request"]["base"]["sha"] = "a" * 40
        result = self._plan(event)
        self.assertEqual("affected", result["scope"])
        self.assertIsNone(result["source"]["changed_paths"])
        self.assertEqual("PR_MERGE_BASE_UNAVAILABLE", result["source"]["comparison_reason"])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         result["host_checks"]["include"])
        self.assertEqual([{"module": name} for name in MODULES],
                         result["modules"]["include"])

    def test_forbidden_routes_reject_before_product_configuration(self):
        # Remove the root configuration. A valid route must reject this dirty
        # checkout, but forbidden routes must be rejected before reaching it.
        (self.root / "ci.yml").unlink()
        for source, target in (("exp", "main"), ("main", "exp"), ("build/dev", "dev"),
                               ("issue/work", "main")):
            with self.subTest(source=source, target=target):
                with self.assertRaisesRegex(ConfigError, "unsupported branch integration"):
                    self._plan(self._pr(source=source, target=target))
        event = self._pr()
        event["pull_request"]["head"]["repo"]["id"] = 102
        with self.assertRaisesRegex(ConfigError, "foreign"):
            self._plan(event)
        with self.assertRaisesRegex(ConfigError, "clean checkout"):
            self._plan(self._pr())

    def test_reference_local_issue_to_main_is_separate(self):
        event = self._pr(target="main")
        evidence = ci.plan_changes(self.root, "pull_request", event, event_sha=self.merge,
                                   repository_id=REPOSITORY_ID, source_ref=PR_REF)
        self.assertEqual({"policy": "reference-local", "kind": "temporary",
                          "source": "issue/work", "target": "main"},
                         policy.route_for_ci(evidence, reference_local=True))
        with self.assertRaises(policy.MergePolicyError):
            policy.route_for_ci(evidence)
        with self.assertRaises(ConfigError):
            self._plan(event)

    def test_declared_roles_cannot_expand_routes(self):
        config = self.root / "ci.yml"
        text = config.read_text(encoding="utf-8")
        config.write_text(text.replace("stable: main", "stable: other"),
                          encoding="utf-8")
        changed = self._commit("unsupported roles")
        event = self._pr()
        event["pull_request"]["head"]["sha"] = changed
        with self.assertRaisesRegex(ConfigError, "branch roles"):
            ci.plan_consumer(self.root, "pull_request", event, event_sha=self.merge,
                             repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def test_hosted_cli_is_read_only_and_rejects_invalid_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event = self._pr()
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = dict(os.environ, GITHUB_EVENT_PATH=str(event_path),
                       GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.merge,
                       GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                       PYTHONDONTWRITEBYTECODE="1")
            args = [sys.executable, "-m", "cad_reference_ci.ci",
                    "--root", str(self.root), "--plan-consumer"]
            result = subprocess.run(args, env=env, text=True, capture_output=True, check=True)
            self.assertEqual(self._plan(event), json.loads(result.stdout))
            self.assertEqual("", self._git("status", "--porcelain"))
            event_path.write_text(json.dumps(self._pr(source="exp", target="main")),
                                  encoding="utf-8")
            result = subprocess.run(args, env=env, text=True, capture_output=True)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", result.stdout)
            self.assertIn("unsupported branch integration", result.stderr)

    def _assert_full(self, result):
        self.assertEqual("full", result["scope"])
        self.assertEqual("FIXTURE_FULL_SCOPE", result["scope_reason"])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         result["host_checks"]["include"])
        self.assertEqual([{"module": name} for name in MODULES],
                         result["modules"]["include"])
        self.assertEqual({"FULL_REQUESTED"},
                         {row["reason"] for row in result["modules"]["decisions"]})
        self.assertEqual({"lib", "tool"}, {
            row["project"] for row in result["host_checks"]["decisions"] if row["required"]})

    def _pr(self, source="issue/work", target="dev", draft=True):
        return {"action": "synchronize" if draft else "ready_for_review",
                "number": 12, "repository": {"id": REPOSITORY_ID},
                "pull_request": {"number": 12, "draft": draft,
                    "head": {"ref": source, "sha": self.head, "repo": {"id": REPOSITORY_ID}},
                    "base": {"ref": target, "sha": self.base, "repo": {"id": REPOSITORY_ID}}}}

    def _plan(self, event):
        return ci.plan_consumer(self.root, "pull_request", event, event_sha=self.merge,
                                repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _commit(self, message):
        self._git("add", "-A")
        self._git("commit", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.STDOUT, text=True).strip()
