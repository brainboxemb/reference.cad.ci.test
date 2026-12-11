"""Verify installed CI change evidence against independent real Git histories."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import ci, runner
from cad_reference_ci.roots import ConfigError


CONSUMER = Path(__file__).resolve().parents[2] / "root"
REPOSITORY_ID = 101
PR_REF = "refs/pull/7/merge"
BRANCH_REF = "refs/heads/dev"
EXPECTED_PATHS = ["config.yml", "docs/note.md", "obsolete.py"]


class ChangePlanningTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self._git("init", "-b", "main")
        self._git("config", "user.name", "CI Test")
        self._git("config", "user.email", "ci@example.invalid")
        (self.root / "config.yml").write_text("schema: 1\n", encoding="utf-8")
        (self.root / "obsolete.py").write_text("pass\n", encoding="utf-8")
        self.base = self._commit("initial")
        self._git("checkout", "-b", "issue/changes")
        (self.root / "docs").mkdir()
        self._git("mv", "config.yml", "docs/note.md")
        self._git("rm", "obsolete.py")
        self.head = self._commit("rename and delete")
        self._git("checkout", "main")
        (self.root / "target-only.txt").write_text("target\n", encoding="utf-8")
        self.target = self._commit("target-only change")
        self._git("merge", "--no-ff", "--no-edit", self.head)
        self.merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", self.head)
        self._git("commit", "--allow-empty", "-m", "empty")
        self.empty = self._git("rev-parse", "HEAD")
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)

    def test_installed_import_origin(self):
        self.assertTrue(Path(ci.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))

    def test_diverged_pr_head_uses_unique_merge_base(self):
        self._git("checkout", "--detach", self.head)
        actual = self._plan("pull_request", self._pr(), self.merge, PR_REF)
        self.assertEqual({
            "event": "pull_request", "action": "synchronize",
            "repository_id": REPOSITORY_ID, "source_repository_id": REPOSITORY_ID,
            "source_branch": "issue/changes", "target_branch": "dev", "draft": True,
            "event_sha": self.merge, "checkout_sha": self.head,
            "source_sha": self.head, "target_sha": self.target,
            "comparison_base": self.base, "comparison_head": self.head,
            "changed_paths": EXPECTED_PATHS, "comparison_reason": "PR_HEAD_MERGE_BASE",
        }, actual)

    def test_exact_merge_checkout_uses_ordered_parents(self):
        self._git("checkout", "--detach", self.merge)
        event = self._pr()
        event["action"] = "ready_for_review"
        event["pull_request"]["draft"] = False
        actual = self._plan("pull_request", event, self.merge, PR_REF)
        self.assertEqual(self.merge, actual["checkout_sha"])
        self.assertEqual(self.head, actual["source_sha"])
        self.assertEqual(self.target, actual["comparison_base"])
        self.assertEqual(self.merge, actual["comparison_head"])
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        self.assertEqual("PR_MERGE_PARENTS", actual["comparison_reason"])
        self.assertFalse(actual["draft"])

    def test_wrong_merge_parents_and_unrelated_checkout_rejected(self):
        self._git("checkout", "--detach", self.merge)
        event = self._pr()
        event["pull_request"]["base"]["sha"] = self.base
        with self.assertRaisesRegex(ConfigError, "merge parents"):
            self._plan("pull_request", event, self.merge, PR_REF)
        event = self._pr()
        event["pull_request"]["head"]["sha"] = self.target
        event["pull_request"]["base"]["sha"] = self.head
        with self.assertRaisesRegex(ConfigError, "merge parents"):
            self._plan("pull_request", event, self.merge, PR_REF)
        self._git("checkout", "--detach", self.empty)
        with self.assertRaisesRegex(ConfigError, "checkout does not match"):
            self._plan("pull_request", self._pr(), self.merge, PR_REF)

    def test_push_rename_delete_and_empty_commit(self):
        self._git("checkout", "--detach", self.head)
        actual = self._plan("push", self._push(self.base, self.head), self.head, BRANCH_REF)
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        self.assertEqual(self.base, actual["comparison_base"])
        self.assertEqual(self.head, actual["comparison_head"])
        self.assertEqual("PUSH_ANCESTOR", actual["comparison_reason"])
        self._git("checkout", "--detach", self.empty)
        actual = self._plan("push", self._push(self.head, self.empty), self.empty, BRANCH_REF)
        self.assertEqual([], actual["changed_paths"])
        self.assertEqual("PUSH_ANCESTOR", actual["comparison_reason"])

    def test_optional_raw_change_entries_preserve_modes_and_status(self):
        self._git("checkout", "--detach", self.head)
        self.assertNotIn("change_entries", self._plan("pull_request", self._pr(), self.merge, PR_REF))
        actual = self._plan("pull_request", self._pr(), self.merge, PR_REF, change_entries=True)
        self.assertEqual([
            {"path": "config.yml", "status": "D", "old_mode": "100644", "new_mode": "000000"},
            {"path": "docs/note.md", "status": "A", "old_mode": "000000", "new_mode": "100644"},
            {"path": "obsolete.py", "status": "D", "old_mode": "100644", "new_mode": "000000"},
        ], actual["change_entries"])
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        (self.root / "docs/executable.md").write_text("note\n", encoding="utf-8")
        (self.root / "docs/type.md").write_text("note\n", encoding="utf-8")
        before = self._commit("mode baseline")
        (self.root / "docs/executable.md").chmod(0o755)
        (self.root / "docs/note.md").write_text("revised\n", encoding="utf-8")
        (self.root / "docs/type.md").unlink()
        (self.root / "docs/type.md").symlink_to("note.md")
        (self.root / "new.md").write_text("new\n", encoding="utf-8")
        after = self._commit("mode and type changes")
        actual = self._plan("push", self._push(before, after), after, BRANCH_REF,
                            change_entries=True)
        self.assertEqual([
            {"path": "docs/executable.md", "status": "M", "old_mode": "100644", "new_mode": "100755"},
            {"path": "docs/note.md", "status": "M", "old_mode": "100644", "new_mode": "100644"},
            {"path": "docs/type.md", "status": "T", "old_mode": "100644", "new_mode": "120000"},
            {"path": "new.md", "status": "A", "old_mode": "000000", "new_mode": "100644"},
        ], actual["change_entries"])
        self.assertEqual([row["path"] for row in actual["change_entries"]], actual["changed_paths"])
        self._git("checkout", "--detach", self.empty)
        for previous, expected in ((self.head, []), ("f" * 40, None)):
            actual = self._plan("push", self._push(previous, self.empty), self.empty,
                                BRANCH_REF, change_entries=True)
            self.assertEqual(expected, actual["change_entries"])
            self.assertEqual(expected, actual["changed_paths"])

    def test_regular_first_parent_uses_complete_verified_entries_without_path_policy(self):
        self._git("checkout", "--detach", self.head)
        (self.root / "docs/note.md").write_text("revised\n", encoding="utf-8")
        (self.root / "docs/changes").mkdir()
        (self.root / "docs/changes/0001-fixture.md").write_text("new\n", encoding="utf-8")
        after = self._commit("regular narrative change")
        event = self._push(self.head, after)
        baseline = self._plan("push", event, after, BRANCH_REF, change_entries=True)
        self.assertNotIn("regular_first_parent", baseline)
        actual = self._plan("push", event, after, BRANCH_REF, change_entries=True,
                            regular_first_parent=True)
        self.assertEqual({"eligible": True, "reason": "REGULAR_FIRST_PARENT_CHANGES"},
                         actual.pop("regular_first_parent"))
        self.assertEqual(baseline, actual)
        self.assertEqual([
            {"path": "docs/changes/0001-fixture.md", "status": "A",
             "old_mode": "000000", "new_mode": "100644"},
            {"path": "docs/note.md", "status": "M",
             "old_mode": "100644", "new_mode": "100644"},
        ], actual["change_entries"])

        # The common gate does not decide which regular files are narrative.
        (self.root / "source.rs").write_text("// source\n", encoding="utf-8")
        (self.root / "docs/user_manual.md").write_text("manual\n", encoding="utf-8")
        latest = self._commit("regular product and package files")
        actual = self._plan("push", self._push(after, latest), latest, BRANCH_REF,
                            change_entries=True, regular_first_parent=True)
        self.assertEqual({"eligible": True, "reason": "REGULAR_FIRST_PARENT_CHANGES"},
                         actual["regular_first_parent"])
        self.assertEqual(["docs/user_manual.md", "source.rs"], actual["changed_paths"])
        stale = self._plan("push", self._push(self.head, latest), latest, BRANCH_REF,
                           change_entries=True, regular_first_parent=True)
        self.assertEqual({"eligible": False, "reason": "COMPARISON_BASE_NOT_FIRST_PARENT"},
                         stale["regular_first_parent"])
        self.assertEqual(4, len(stale["change_entries"]))

    def test_regular_first_parent_refuses_empty_unavailable_and_nonregular_changes(self):
        cases = ((self.base, self.head, "NON_REGULAR_CHANGE"),
                 (self.head, self.empty, "EMPTY_COMPARISON"),
                 ("f" * 40, self.head, "COMPARISON_UNAVAILABLE"),
                 (self.target, self.head, "COMPARISON_UNAVAILABLE"))
        for before, after, reason in cases:
            with self.subTest(before=before, after=after):
                self._git("checkout", "--detach", after)
                event = self._push(before, after)
                actual = self._plan("push", event, after, BRANCH_REF,
                                    change_entries=True, regular_first_parent=True)
                self.assertEqual({"eligible": False, "reason": reason},
                                 actual.pop("regular_first_parent"))
                self.assertEqual(self._plan("push", event, after, BRANCH_REF,
                                            change_entries=True), actual)

        for variant in ("deletion", "rename", "executable", "symlink", "gitlink"):
            with self.subTest(variant=variant):
                self._git("checkout", "--detach", self.head)
                path = self.root / "docs/note.md"
                if variant == "deletion":
                    path.unlink()
                elif variant == "rename":
                    self._git("mv", "docs/note.md", "docs/renamed.md")
                elif variant == "executable":
                    path.chmod(0o755)
                elif variant == "symlink":
                    path.unlink()
                    path.symlink_to("../target-only.txt")
                else:
                    self._git("update-index", "--add", "--cacheinfo",
                              f"160000,{self.base},dependency")
                if variant == "gitlink":
                    self._git("commit", "-m", variant)
                    after = self._git("rev-parse", "HEAD")
                else:
                    after = self._commit(variant)
                actual = self._plan("push", self._push(self.head, after), after,
                                    BRANCH_REF, change_entries=True,
                                    regular_first_parent=True)
                self.assertEqual({"eligible": False, "reason": "NON_REGULAR_CHANGE"},
                                 actual["regular_first_parent"])

    def test_regular_first_parent_pr_requires_exact_event_target_not_merge_base(self):
        self._git("checkout", "--detach", self.base)
        (self.root / "README.md").write_text("note\n", encoding="utf-8")
        head = self._commit("regular candidate note")
        self._git("checkout", "--detach", self.target)
        self._git("merge", "--no-ff", "--no-edit", head)
        merge = self._git("rev-parse", "HEAD")
        event = self._pr()
        event["pull_request"]["head"]["sha"] = head
        event["before"] = self.base
        options = {"change_entries": True, "draft_feedback": True,
                   "regular_first_parent": True}
        merged = self._plan("pull_request", event, merge, PR_REF, **options)
        self.assertEqual({"eligible": True, "reason": "REGULAR_FIRST_PARENT_CHANGES"},
                         merged["regular_first_parent"])
        self.assertEqual(self.target, merged["comparison_base"])
        self.assertEqual(["README.md"], merged["changed_paths"])
        self.assertEqual(["README.md"], merged["draft_comparison"]["changed_paths"])
        self._git("checkout", "--detach", head)
        candidate = self._plan("pull_request", event, merge, PR_REF, **options)
        self.assertEqual({"eligible": False, "reason": "PR_TARGET_NOT_COMPARISON_BASE"},
                         candidate["regular_first_parent"])
        self.assertEqual(self.base, candidate["comparison_base"])
        self.assertEqual(["README.md"], candidate["changed_paths"])

    def test_regular_first_parent_hosted_cli_and_invalid_requests(self):
        self._git("checkout", "--detach", self.head)
        event = self._push(self.base, self.head)
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = dict(os.environ, GITHUB_EVENT_PATH=str(event_path),
                       GITHUB_EVENT_NAME="push", GITHUB_SHA=self.head,
                       GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=BRANCH_REF,
                       PYTHONPATH=str(CONSUMER / "modules/ci/src"))
            command = [sys.executable, "-m", "cad_reference_ci.ci",
                       "--root", str(self.root)]
            actual = json.loads(subprocess.check_output(
                command + ["--plan-changes", "--change-entries", "--regular-first-parent"],
                env=env, text=True))
            self.assertEqual(self._plan("push", event, self.head, BRANCH_REF,
                                        change_entries=True, regular_first_parent=True), actual)
            for args in (["--plan-changes", "--regular-first-parent"],
                         ["--plan-consumer", "--regular-first-parent"]):
                with self.subTest(args=args):
                    result = subprocess.run(command + args, env=env, text=True,
                                            capture_output=True, check=False)
                    self.assertNotEqual(0, result.returncode)
                    self.assertEqual("", result.stdout)
                    self.assertIn("requires --plan-changes and --change-entries", result.stderr)
        with self.assertRaises(ConfigError):
            self._plan("push", event, self.head, BRANCH_REF, regular_first_parent=True)

    def test_unavailable_history_is_not_an_empty_diff(self):
        self._git("checkout", "--detach", self.head)
        for before, reason in ((None, "PUSH_BEFORE_UNAVAILABLE"),
                               ("0" * 40, "PUSH_BEFORE_UNAVAILABLE"),
                               ("f" * 40, "PUSH_BEFORE_UNAVAILABLE"),
                               (self.target, "PUSH_BEFORE_NOT_ANCESTOR")):
            with self.subTest(before=before):
                actual = self._plan("push", self._push(before, self.head),
                                    self.head, BRANCH_REF)
                self.assertIsNone(actual["changed_paths"])
                self.assertEqual(reason, actual["comparison_reason"])
        event = self._pr()
        event["pull_request"]["base"]["sha"] = "f" * 40
        actual = self._plan("pull_request", event, self.merge, PR_REF)
        self.assertIsNone(actual["changed_paths"])
        self.assertEqual("PR_MERGE_BASE_UNAVAILABLE", actual["comparison_reason"])

    def test_manual_dispatch_has_no_implicit_comparison(self):
        actual = self._plan("workflow_dispatch", {
            "repository": {"id": REPOSITORY_ID}, "ref": "dev",
        }, self.empty, BRANCH_REF)
        self.assertEqual(self.empty, actual["checkout_sha"])
        self.assertEqual("dev", actual["source_branch"])
        self.assertIsNone(actual["changed_paths"])
        self.assertEqual("MANUAL_DISPATCH", actual["comparison_reason"])

    def test_invalid_events_rejected(self):
        event = self._push(self.head, self.empty)
        for key, value in (("after", self.head), ("ref", "refs/heads/main"),
                           ("repository", {"id": 102})):
            with self.subTest(key=key):
                bad = dict(event, **{key: value})
                with self.assertRaises(ConfigError):
                    self._plan("push", bad, self.empty, BRANCH_REF)
        with self.assertRaises(ConfigError):
            self._plan("push", event, self.empty, "refs/heads/../dev")
        with self.assertRaises(ConfigError):
            self._plan("schedule", event, self.empty, BRANCH_REF)
        with self.assertRaises(ConfigError):
            self._plan("push", event, self.head, BRANCH_REF)

    def test_foreign_pr_source_identity_is_preserved_not_authorized(self):
        self._git("checkout", "--detach", self.head)
        event = self._pr()
        event["pull_request"]["head"]["repo"]["id"] = 102
        actual = self._plan("pull_request", event, self.merge, PR_REF)
        self.assertEqual(102, actual["source_repository_id"])
        self.assertEqual(REPOSITORY_ID, actual["repository_id"])
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        event["pull_request"]["base"]["repo"]["id"] = 102
        with self.assertRaises(ConfigError):
            self._plan("pull_request", event, self.merge, PR_REF)

    def test_shallow_merge_identity_known_but_diff_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "shallow"
            subprocess.run(
                ["git", "clone", "--depth=1", "--branch", "main",
                 self.root.as_uri(), str(clone)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            actual = ci.plan_changes(clone, "pull_request", self._pr(),
                                     event_sha=self.merge, repository_id=REPOSITORY_ID,
                                     source_ref=PR_REF)
            self.assertEqual(self.merge, actual["checkout_sha"])
            self.assertEqual(self.target, actual["comparison_base"])
            self.assertEqual(self.merge, actual["comparison_head"])
            self.assertIsNone(actual["changed_paths"])
            self.assertEqual("DIFF_UNAVAILABLE", actual["comparison_reason"])
            wrong = self._pr()
            wrong["pull_request"]["base"]["sha"] = self.base
            with self.assertRaisesRegex(ConfigError, "merge parents"):
                ci.plan_changes(clone, "pull_request", wrong,
                                event_sha=self.merge, repository_id=REPOSITORY_ID,
                                source_ref=PR_REF)

    def test_gitlink_pin_change_not_hidden_by_repo_config(self):
        self._git("checkout", "--detach", self.head)
        self._git("update-index", "--add", "--cacheinfo", f"160000,{self.base},dependency")
        self._git("commit", "-m", "first dependency pin")
        before = self._git("rev-parse", "HEAD")
        self._git("update-index", "--cacheinfo", f"160000,{self.head},dependency")
        self._git("commit", "-m", "second dependency pin")
        after = self._git("rev-parse", "HEAD")
        self._git("config", "diff.ignoreSubmodules", "all")
        self.assertEqual("", self._git("diff", "--name-only", before, after))
        actual = self._plan("push", self._push(before, after), after, BRANCH_REF)
        self.assertEqual(["dependency"], actual["changed_paths"])
        self.assertEqual("PUSH_ANCESTOR", actual["comparison_reason"])
        raw = self._plan("push", self._push(before, after), after, BRANCH_REF, change_entries=True)
        self.assertEqual([{"path": "dependency", "status": "M", "old_mode": "160000",
                           "new_mode": "160000"}], raw["change_entries"])

    def test_hosted_cli_reads_actual_event_and_rejects_bad_context(self):
        self._git("checkout", "--detach", self.head)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps(self._pr()), encoding="utf-8")
            env = dict(os.environ, GITHUB_EVENT_PATH=str(path),
                       GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.merge,
                       GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                       PYTHONPATH=str(CONSUMER / "modules/ci/src"))
            command = [sys.executable, "-m", "cad_reference_ci.ci",
                       "--root", str(self.root), "--plan-changes"]
            actual = json.loads(subprocess.check_output(command, env=env, text=True))
            self.assertEqual(self.head, actual["checkout_sha"])
            self.assertEqual(self.base, actual["comparison_base"])
            self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
            self.assertEqual("PR_HEAD_MERGE_BASE", actual["comparison_reason"])
            self.assertEqual({path}, set(Path(tmp).iterdir()))
            raw = json.loads(subprocess.check_output(
                command + ["--change-entries", "--draft-feedback"], env=env, text=True))
            self.assertEqual(self._plan("pull_request", self._pr(), self.merge, PR_REF,
                                        change_entries=True, draft_feedback=True), raw)
            self.assertIsNone(raw["draft_comparison"]["change_entries"])
            draft = json.loads(subprocess.check_output(
                command + ["--draft-feedback"], env=env, text=True))
            self.assertEqual(EXPECTED_PATHS, draft["changed_paths"])
            self.assertEqual("DRAFT_BEFORE_UNAVAILABLE",
                             draft["draft_comparison"]["comparison_reason"])
            for invalid in (dict(env, GITHUB_SHA="invalid"),
                            dict(env, GITHUB_REPOSITORY_ID="999")):
                with self.subTest(env=invalid["GITHUB_SHA"]):
                    result = subprocess.run(command, env=invalid, text=True,
                                            capture_output=True, check=False)
                    self.assertNotEqual(0, result.returncode)
                    self.assertEqual("", result.stdout)
            result = subprocess.run(command + ["--changed"], env=env, text=True,
                                    capture_output=True, check=False)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", result.stdout)

    def test_draft_incremental_preserves_complete_software_changes(self):
        self._git("checkout", "--detach", self.head)
        (self.root / "docs/note.md").write_text("later draft note\n", encoding="utf-8")
        new_head = self._commit("draft documentation only")
        self._git("checkout", "--detach", self.target)
        self._git("merge", "--no-ff", "--no-edit", new_head)
        new_merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", new_head)
        event = self._pr()
        event["pull_request"]["head"]["sha"] = new_head
        event["before"] = self.head
        actual = ci.plan_changes(self.root, "pull_request", event,
                                 event_sha=new_merge, repository_id=REPOSITORY_ID,
                                 source_ref=PR_REF, draft_feedback=True)
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        self.assertEqual(self.base, actual["comparison_base"])
        self.assertEqual({
            "comparison_base": self.head, "comparison_head": new_head,
            "changed_paths": ["docs/note.md"],
            "comparison_reason": "PR_DRAFT_INCREMENTAL",
        }, actual["draft_comparison"])
        raw = self._plan("pull_request", event, new_merge, PR_REF,
                         draft_feedback=True, change_entries=True)
        self.assertEqual(EXPECTED_PATHS, raw["changed_paths"])
        self.assertEqual([{"path": "docs/note.md", "status": "M", "old_mode": "100644",
                           "new_mode": "100644"}], raw["draft_comparison"]["change_entries"])
        # The synthetic checkout must use the same head-to-head incremental comparison.
        self._git("checkout", "--detach", new_merge)
        merged = ci.plan_changes(self.root, "pull_request", event,
                                 event_sha=new_merge, repository_id=REPOSITORY_ID,
                                 source_ref=PR_REF, draft_feedback=True)
        self.assertEqual(EXPECTED_PATHS, merged["changed_paths"])
        self.assertEqual(actual["draft_comparison"], merged["draft_comparison"])
        event["pull_request"]["draft"] = False
        event["action"] = "ready_for_review"
        ready = self._plan("pull_request", event, new_merge, PR_REF)
        self.assertEqual(EXPECTED_PATHS, ready["changed_paths"])
        self.assertNotIn("draft_comparison", ready)
        with self.assertRaisesRegex(ConfigError, "draft feedback requires"):
            ci.plan_changes(self.root, "pull_request", event,
                            event_sha=new_merge, repository_id=REPOSITORY_ID,
                            source_ref=PR_REF, draft_feedback=True)

    def test_draft_previous_commit_unavailable_does_not_replace_complete_paths(self):
        self._git("checkout", "--detach", self.head)
        blob = self._git("hash-object", "docs/note.md")
        for before in (None, "0" * 40, "f" * 40, blob):
            with self.subTest(before=before):
                event = dict(self._pr(), before=before)
                actual = ci.plan_changes(self.root, "pull_request", event,
                                         event_sha=self.merge, repository_id=REPOSITORY_ID,
                                         source_ref=PR_REF, draft_feedback=True)
                self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
                self.assertIsNone(actual["draft_comparison"]["changed_paths"])
                self.assertEqual("DRAFT_BEFORE_UNAVAILABLE",
                                 actual["draft_comparison"]["comparison_reason"])
        event = dict(self._pr(), action="opened", before=self.base)
        actual = ci.plan_changes(self.root, "pull_request", event,
                                 event_sha=self.merge, repository_id=REPOSITORY_ID,
                                 source_ref=PR_REF, draft_feedback=True)
        self.assertEqual(EXPECTED_PATHS, actual["changed_paths"])
        self.assertIsNone(actual["draft_comparison"]["changed_paths"])
        self.assertEqual("DRAFT_INCREMENTAL_NOT_APPLICABLE",
                         actual["draft_comparison"]["comparison_reason"])
        with self.assertRaises(ConfigError):
            ci.plan_changes(self.root, "push", self._push(self.base, self.head),
                            event_sha=self.head, repository_id=REPOSITORY_ID,
                            source_ref=BRANCH_REF, draft_feedback=True)

    def test_strict_pr_merge_is_opt_in_and_precedes_feedback(self):
        self._git("checkout", "--detach", self.head)
        event = dict(self._pr(), before=self.base)
        for event_sha in (self.merge, self.head):
            with self.subTest(event_sha=event_sha):
                self.assertEqual(EXPECTED_PATHS, self._plan(
                    "pull_request", event, event_sha, PR_REF)["changed_paths"])
                with self.assertRaisesRegex(ConfigError, "verified PR merge checkout required"):
                    self._plan("pull_request", event, event_sha, PR_REF,
                               require_pr_merge=True, draft_feedback=True)
        self._git("checkout", "--detach", self.merge)
        options = {"draft_feedback": True, "change_entries": True}
        default = self._plan("pull_request", event, self.merge, PR_REF, **options)
        self.assertEqual(default, self._plan("pull_request", event, self.merge, PR_REF,
                                             require_pr_merge=True, **options))
        wrong = self._pr()
        wrong["pull_request"]["base"]["sha"] = self.head
        wrong["pull_request"]["head"]["sha"] = self.target
        with self.assertRaisesRegex(ConfigError, "merge parents"):
            self._plan("pull_request", wrong, self.merge, PR_REF,
                       require_pr_merge=True, draft_feedback=True)

    def test_cbpf_owner_complete_and_draft_software_scope(self):
        # The owner rule is from forge_dev_ci/classify.py at the pinned CBPF
        # revision, not a path policy of the shared change planner.
        self._git("checkout", "--detach", self.base)
        (self.root / "README.md").write_text("documentation\n", encoding="utf-8")
        docs_head = self._commit("documentation only")
        (self.root / "config.yml").write_text("schema: 2\n", encoding="utf-8")
        code_head = self._commit("software change")
        (self.root / "README.md").write_text("later draft feedback\n", encoding="utf-8")
        draft_head = self._commit("later documentation")
        for head, before, draft, action, complete, expected in (
                (docs_head, self.base, False, "opened", ["README.md"], False),
                (draft_head, code_head, True, "synchronize", ["README.md", "config.yml"], False),
                (draft_head, "f" * 40, True, "synchronize", ["README.md", "config.yml"], True),
                (draft_head, code_head, False, "ready_for_review", ["README.md", "config.yml"], True)):
            with self.subTest(head=head, before=before, draft=draft):
                self._git("checkout", "--detach", self.target)
                self._git("merge", "--no-ff", "--no-edit", head)
                merged = self._git("rev-parse", "HEAD")
                event = dict(self._pr(), before=before, action=action)
                event["pull_request"]["head"]["sha"] = head
                event["pull_request"]["draft"] = draft
                evidence = self._plan("pull_request", event, merged, PR_REF,
                                      require_pr_merge=True, draft_feedback=draft)
                self.assertEqual(complete, evidence["changed_paths"])
                self.assertEqual(expected, _cbpf_requires_software(evidence))
                # Module and Ready selection never consume incremental paths.
                self.assertEqual(complete, self._plan(
                    "pull_request", event, merged, PR_REF,
                    require_pr_merge=True)["changed_paths"])

    def test_cbpf_owner_push_and_unavailable_comparisons(self):
        self._git("checkout", "--detach", self.head)
        for before, after, paths, expected in (
                (self.base, self.head, EXPECTED_PATHS, True),
                (self.head, self.empty, [], False),
                ("f" * 40, self.head, None, True)):
            self._git("checkout", "--detach", after)
            event = self._push(before, after)
            evidence = self._plan("push", event, after, BRANCH_REF, require_pr_merge=True)
            self.assertEqual(paths, evidence["changed_paths"])
            self.assertEqual(expected, _cbpf_requires_software(evidence))
            self.assertEqual(self._plan("push", event, after, BRANCH_REF), evidence)
        event = {"repository": {"id": REPOSITORY_ID}, "ref": "dev"}
        manual = self._plan("workflow_dispatch", event, self.head, BRANCH_REF,
                            require_pr_merge=True)
        self.assertTrue(_cbpf_requires_software(manual))
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "shallow"
            subprocess.run(
                ["git", "clone", "--depth=1", "--branch", "main",
                 self.root.as_uri(), str(clone)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            evidence = ci.plan_changes(clone, "pull_request", self._pr(),
                                       event_sha=self.merge, repository_id=REPOSITORY_ID,
                                       source_ref=PR_REF, require_pr_merge=True,
                                       draft_feedback=True)
            self.assertIsNone(evidence["changed_paths"])
            self.assertIsNone(evidence["draft_comparison"]["changed_paths"])
            with self.assertRaisesRegex(ValueError, "unavailable PR comparison"):
                _cbpf_requires_software(evidence)

    def test_strict_pr_merge_hosted_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps(self._pr()), encoding="utf-8")
            env = dict(os.environ, GITHUB_EVENT_PATH=str(path),
                       GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.merge,
                       GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                       PYTHONPATH=str(CONSUMER / "modules/ci/src"))
            command = [sys.executable, "-m", "cad_reference_ci.ci",
                       "--root", str(self.root)]
            self._git("checkout", "--detach", self.merge)
            actual = json.loads(subprocess.check_output(
                command + ["--plan-changes", "--require-pr-merge", "--draft-feedback"],
                env=env, text=True))
            self.assertEqual(self._plan("pull_request", self._pr(), self.merge, PR_REF,
                                        require_pr_merge=True, draft_feedback=True), actual)
            self._git("checkout", "--detach", self.head)
            for args in (["--plan-changes", "--require-pr-merge"],
                         ["--plan-consumer", "--require-pr-merge"]):
                result = subprocess.run(command + args, env=env, text=True,
                                        capture_output=True, check=False)
                self.assertNotEqual(0, result.returncode)
                self.assertEqual("", result.stdout)
            self.assertEqual({path}, set(Path(tmp).iterdir()))

    def _plan(self, kind, event, sha, ref, **options):
        return ci.plan_changes(self.root, kind, event, event_sha=sha,
                               repository_id=REPOSITORY_ID, source_ref=ref, **options)

    def _pr(self):
        return {
            "repository": {"id": REPOSITORY_ID}, "number": 7,
            "action": "synchronize", "pull_request": {
                "number": 7, "draft": True,
                "head": {"ref": "issue/changes", "sha": self.head,
                         "repo": {"id": REPOSITORY_ID}},
                "base": {"ref": "dev", "sha": self.target,
                         "repo": {"id": REPOSITORY_ID}},
            },
        }

    def _push(self, before, after):
        return {"repository": {"id": REPOSITORY_ID}, "ref": BRANCH_REF,
                "before": before, "after": after}

    def _commit(self, message):
        self._git("add", "-A")
        self._git("commit", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], text=True,
            stderr=subprocess.DEVNULL).strip()


def _cbpf_requires_software(evidence):
    """Representative CBPF caller decision, using only shared comparison evidence."""
    paths = evidence["changed_paths"]
    if evidence["event"] == "pull_request":
        incremental = evidence.get("draft_comparison", {}).get("changed_paths")
        if incremental is not None:
            paths = incremental
        if paths is None:
            raise ValueError("unavailable PR comparison")
    return paths is None or any(not path.endswith(".md") for path in paths)


class ModulePlanningTests(unittest.TestCase):
    def setUp(self):
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)

    def test_exact_installed_module_selection_and_reasons(self):
        all_modules = ("branch-cleanup", "ci", "merge-policy", "release", "run-evidence")
        release_path = "modules/release/src/cad_reference_release/snapshot.py"
        workflow_path = ".github/workflows/ci.yml"
        cases = (
            (None, dict.fromkeys(all_modules, "FULL_REQUESTED")),
            ([], {}),
            ([release_path], {"release": "MODULE_CHANGED"}),
            ([workflow_path], {"ci": "WATCH_MATCH", "run-evidence": "WATCH_MATCH"}),
            (["ci.yml"], dict.fromkeys(all_modules, "UNOWNED_CHANGE")),
            ([release_path, workflow_path], {"ci": "WATCH_MATCH",
                                            "release": "MODULE_CHANGED",
                                            "run-evidence": "WATCH_MATCH"}),
        )
        for paths, selected in cases:
            with self.subTest(paths=paths):
                actual = ci.plan_modules(CONSUMER, paths)
                self.assertEqual({
                    "include": [{"module": name} for name in all_modules if name in selected],
                    "decisions": [
                        {"subject": f"module:{name}", "selected": name in selected,
                         "reason": selected.get(name, "MODULE_UNCHANGED")}
                        for name in all_modules
                    ],
                }, actual)

    def test_invalid_module_change_path_is_rejected(self):
        with self.assertRaises(ConfigError):
            ci.plan_modules(CONSUMER, ["../outside.py"])
