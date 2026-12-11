"""Verify the composed consumer plan using installed CI and policy modules."""

import copy
import hashlib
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


class ConsumerFixture:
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
        self.policy_event_sha = self.merge
        self._git("checkout", "--detach", self.head)
        self.assertTrue(Path(ci.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        self.assertTrue(Path(policy.__file__).resolve().is_relative_to(
            CONSUMER / "modules/merge-policy/src"))

    def _policy_candidate(self, updates, *, remove=(), draft=False, start=None):
        self._git("checkout", "--detach", start or self.head)
        for name, value in updates.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        for name in remove:
            self._git("rm", "-r", name)
        if not updates and not remove:
            self._git("commit", "--allow-empty", "-m", "empty candidate")
            head = self._git("rev-parse", "HEAD")
        else:
            head = self._commit("candidate policy")
        self._git("checkout", "--detach", self.base)
        self._git("merge", "--no-ff", "--no-edit", head)
        merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", head)
        self.policy_event_sha = merge
        event = self._pr(draft=draft)
        event["pull_request"]["head"]["sha"] = head
        plan = ci.plan_consumer(self.root, "pull_request", event, event_sha=merge,
                                repository_id=REPOSITORY_ID, source_ref=PR_REF)
        return plan, event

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


class ConsumerPlanAcceptance(ConsumerFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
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
                self.assertEqual([], draft["modules"]["include"])
                self.assertEqual({"MODULE_UNCHANGED"},
                                 {row["reason"] for row in draft["modules"]["decisions"]})
                self.assertEqual([{"path": LIB_PATH, "reason": "PRODUCT_OWNED"}],
                                 draft["impact"])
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

    def test_exact_configuration_inventory_and_deterministic_digest(self):
        plan = self._plan(self._pr())
        expected_paths = {"ci.yml"}
        for fixture in ("cad", "lib", "minimal", "tool"):
            for name in ("ci.yml", "build.yml"):
                expected_paths.add(f"fixtures/{fixture}/root/{name}")
        for module in MODULES:
            for name in ("ci.yml", "pyproject.toml"):
                expected_paths.add(f"modules/{module}/{name}")
        expected = {}
        for path in sorted(expected_paths):
            content = subprocess.check_output(
                ["git", "-C", str(self.root), "show", f"{self.head}:{path}"])
            expected[path] = hashlib.sha256(content).hexdigest()
        self.assertEqual(expected, plan["configuration"])
        self.assertEqual("consumer-plan", plan["kind"])
        self.assertEqual(1, plan["schema"])
        self.assertEqual(self._digest(plan), plan["plan_sha256"])
        self.assertEqual(plan, self._plan(self._pr()))
        self.assertEqual(plan, self._verify(plan, self._pr()))

    def test_retained_plan_cannot_be_weakened_or_reused_for_another_event(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        weakened = copy.deepcopy(plan)
        weakened["host_checks"]["include"] = [{"project": "lib"}]
        with self.assertRaisesRegex(ConfigError, "digest mismatch"):
            self._verify(weakened, event)
        weakened["plan_sha256"] = self._digest(weakened)
        with self.assertRaisesRegex(ConfigError, "differs from exact event"):
            self._verify(weakened, event)
        with self.assertRaisesRegex(ConfigError, "differs from exact event"):
            self._verify(plan, self._pr())
        self._git("checkout", "--detach", self.base)
        with self.assertRaises(ConfigError):
            self._verify(plan, event)

    def test_ignored_untracked_module_metadata_is_rejected(self):
        self._ignore("modules/hidden/")
        hidden = self.root / "modules/hidden"
        hidden.mkdir()
        (hidden / "ci.yml").write_text(
            "schema: 1\nid: hidden\nkind: python\n", encoding="utf-8")
        (hidden / "pyproject.toml").write_text(
            '[project]\nname = "hidden"\nversion = "0.1.0"\n', encoding="utf-8")
        self.assertEqual("", self._git("status", "--porcelain"))
        with self.assertRaisesRegex(ConfigError, "module configuration inventory"):
            self._plan(self._pr())

    def test_missing_tracked_module_metadata_is_rejected(self):
        path = "modules/release/ci.yml"
        self._git("update-index", "--skip-worktree", path)
        (self.root / path).unlink()
        self.assertEqual("", self._git("status", "--porcelain"))
        with self.assertRaisesRegex(ConfigError, "module configuration inventory"):
            self._plan(self._pr())

    def test_ignored_untracked_project_configuration_is_rejected(self):
        path = "fixtures/tool/root/build.yml"
        original = (self.root / path).read_bytes()
        self._git("rm", path)
        changed = self._commit("remove required configuration")
        self._ignore(path)
        (self.root / path).write_bytes(original)
        self.assertEqual("", self._git("status", "--porcelain"))
        event = {"repository": {"id": REPOSITORY_ID}, "ref": "refs/heads/dev",
                 "before": self.head, "after": changed}
        with self.assertRaisesRegex(ConfigError, "not a tracked regular file"):
            ci.plan_consumer(self.root, "push", event, event_sha=changed,
                             repository_id=REPOSITORY_ID, source_ref="refs/heads/dev")

    def test_configuration_modified_but_hidden_from_status_is_rejected(self):
        path = "fixtures/tool/root/build.yml"
        self._git("update-index", "--assume-unchanged", path)
        target = self.root / path
        original = target.read_bytes()
        changed = original.replace(b"test", b"jobx")
        self.assertNotEqual(original, changed)
        self.assertEqual(len(original), len(changed))
        target.write_bytes(changed)
        self.assertEqual("", self._git("status", "--porcelain"))
        with self.assertRaisesRegex(ConfigError, "differs from committed source"):
            self._plan(self._pr())

    def test_product_watch_selects_only_matching_shared_module(self):
        path = "modules/release/ci.yml"
        config = (self.root / path).read_text(encoding="utf-8")
        plan = self._variant([LIB_PATH], baseline_updates={
            path: config + f"  - {LIB_PATH}\n",
        })
        self.assertEqual([{"project": "lib"}], plan["host_checks"]["include"])
        self.assertEqual([{"module": "release"}], plan["modules"]["include"])
        self.assertEqual("WATCH_MATCH", next(row["reason"]
            for row in plan["modules"]["decisions"] if row["subject"] == "module:release"))
        self.assertEqual([{"path": LIB_PATH, "reason": "PRODUCT_OWNED"}], plan["impact"])

    def test_module_test_only_and_mixed_changes_keep_separate_owner_scope(self):
        test_path = "modules/release/tests/test_snapshot.py"
        plan = self._variant([test_path])
        self.assertEqual([test_path], plan["source"]["changed_paths"])
        self.assertEqual([{"path": test_path, "reason": "MODULE_TEST_ONLY"}], plan["impact"])
        self.assertEqual([], plan["host_checks"]["changed_paths"])
        self.assertEqual([], plan["host_checks"]["include"])
        self.assertEqual([{"module": "release"}], plan["modules"]["include"])
        mixed = self._variant([LIB_PATH, test_path])
        self.assertEqual([LIB_PATH, test_path], mixed["source"]["changed_paths"])
        self.assertEqual([{"path": LIB_PATH, "reason": "PRODUCT_OWNED"},
                          {"path": test_path, "reason": "MODULE_TEST_ONLY"}], mixed["impact"])
        self.assertEqual([LIB_PATH], mixed["host_checks"]["changed_paths"])
        self.assertEqual([{"project": "lib"}], mixed["host_checks"]["include"])
        self.assertEqual([{"module": "release"}], mixed["modules"]["include"])
        ready = self._variant([test_path], draft=False)
        self._assert_full(ready)
        self.assertIsNone(ready["impact"])

    def test_shared_source_full_impact_and_unknown_changes_are_conservative(self):
        path = "modules/release/src/cad_reference_release/snapshot.py"
        source = self._variant([path])
        self.assertEqual([{"path": path, "reason": "SHARED_OR_UNKNOWN"}], source["impact"])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         source["host_checks"]["include"])
        self.assertEqual([{"module": "release"}], source["modules"]["include"])
        path = "modules/release/ci.yml"
        config = (self.root / path).read_text(encoding="utf-8")
        test_path = "modules/release/tests/test_snapshot.py"
        full = self._variant([test_path], baseline_updates={path: config + "impact: full\n"})
        self.assertEqual([{"path": test_path, "reason": "SHARED_OR_UNKNOWN"}], full["impact"])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         full["host_checks"]["include"])
        self.assertEqual([{"module": name} for name in MODULES], full["modules"]["include"])
        self.assertEqual({"FULL_IMPACT"}, {row["reason"] for row in full["modules"]["decisions"]})
        unknown = self._variant(["notes.md"])
        self.assertEqual([{"path": "notes.md", "reason": "SHARED_OR_UNKNOWN"}], unknown["impact"])
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         unknown["host_checks"]["include"])
        self.assertEqual([{"module": name} for name in MODULES], unknown["modules"]["include"])

    def test_standalone_declared_product_subroots_do_not_claim_shared_paths(self):
        root = self.root / "fixtures/lib/root"
        updates = {name: (root / name).read_text(encoding="utf-8")
                   for name in ("ci.yml", "build.yml")}
        for folder in ("src", "tests"):
            for path in (root / folder).rglob("*.py"):
                updates[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
        product = self._variant(["src/fixture_library.py"], baseline_updates=updates)
        self.assertEqual([{"path": "src/fixture_library.py", "reason": "PRODUCT_OWNED"}],
                         product["impact"])
        self.assertEqual([{"project": "default"}], product["host_checks"]["include"])
        self.assertEqual([], product["modules"]["include"])
        unknown = self._variant(["notes.md"], baseline_updates=updates)
        self.assertEqual([{"path": "notes.md", "reason": "SHARED_OR_UNKNOWN"}],
                         unknown["impact"])
        self.assertEqual([{"project": "default"}], unknown["host_checks"]["include"])
        self.assertEqual([{"module": name} for name in MODULES], unknown["modules"]["include"])

    def test_policy_gate_binds_exact_target_and_all_durable_paths(self):
        event = self._pr()
        plan = self._plan(event)
        receipt = self._policy(plan, event)
        self.assertEqual(self.base, receipt["target_sha"])
        self.assertEqual(plan["plan_sha256"], receipt["plan_sha256"])
        expected = ["ci.yml"]
        expected.extend(f"fixtures/{name}/root/ci.yml"
                        for name in ("cad", "lib", "minimal", "tool"))
        expected.extend(f"modules/{name}/{file}" for name in MODULES
                        for file in ("ci.yml", "pyproject.toml"))
        self.assertEqual(sorted(expected), receipt["verified_paths"])
        self._git("checkout", "--detach", self.merge)
        self.assertEqual(self.base, self._policy(self._plan(event), event)["target_sha"])

    def test_policy_gate_allows_build_request_but_not_host_disable(self):
        build = "fixtures/tool/root/build.yml"
        plan, event = self._policy_candidate({build: "schema: 1\nbranch: issue/work\ntasks: [build]\n"})
        self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                         plan["host_checks"]["include"])
        self.assertNotIn(build, self._policy(plan, event)["verified_paths"])
        path = "fixtures/tool/root/ci.yml"
        text = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({path: text.replace("host_tests: true", "host_tests: false")})
        self.assertEqual([{"project": "lib"}], plan["host_checks"]["include"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._policy(plan, event)

    def test_policy_gate_rejects_removed_project_or_module(self):
        config = (self.root / "ci.yml").read_text(encoding="utf-8")
        plan, event = self._policy_candidate({
            "ci.yml": config.replace("    tool: fixtures/tool/root\n", "")})
        self.assertNotIn("tool", [row["project"] for row in plan["host_checks"]["decisions"]])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change: ci.yml"):
            self._policy(plan, event)
        plan, event = self._policy_candidate({}, remove=("modules/release",))
        self.assertNotIn({"module": "release"}, plan["modules"]["include"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change: modules/release/ci.yml"):
            self._policy(plan, event)

    def test_policy_gate_rejects_added_module_and_changed_dependencies(self):
        plan, event = self._policy_candidate({
            "modules/extra/ci.yml": "schema: 1\nid: extra\nkind: python\n",
            "modules/extra/pyproject.toml": '[project]\nname = "extra"\nversion = "1.0"\n',
        })
        self.assertIn({"module": "extra"}, plan["modules"]["include"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change: modules/extra/ci.yml"):
            self._policy(plan, event)
        path = "modules/release/pyproject.toml"
        self._git("checkout", "--detach", self.head)
        text = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({path: text + "\n# changed dependency policy\n"})
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._policy(plan, event)

    def test_policy_gate_rejects_test_root_and_module_impact_changes(self):
        path = "fixtures/tool/root/ci.yml"
        config = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({
            path: config.replace("tests: tests", "tests: alternate"),
            "fixtures/tool/root/alternate/test_tool.py": "import unittest\n",
        })
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._policy(plan, event)
        self._git("checkout", "--detach", self.head)
        path = "modules/release/ci.yml"
        config = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({path: config + "impact: full\n"})
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._policy(plan, event)

    def test_policy_gate_rejects_target_policy_divergence_and_missing_target(self):
        self._git("checkout", "--detach", self.base)
        path = self.root / "fixtures/tool/root/ci.yml"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("\n# target policy change\n")
        target = self._commit("target policy change")
        self._git("checkout", "--detach", self.head)
        event = self._pr()
        event["pull_request"]["base"]["sha"] = target
        plan = self._plan(event)
        self.assertEqual(self.base, plan["source"]["comparison_base"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._policy(plan, event)
        event["pull_request"]["base"]["sha"] = "a" * 40
        plan = self._plan(event)
        with self.assertRaisesRegex(ConfigError, "cannot read committed configuration inventory"):
            self._policy(plan, event)

    def test_policy_gate_rejects_non_pr_and_tampered_plan(self):
        event = self._pr()
        plan = self._plan(event)
        plan["scope"] = "full"
        with self.assertRaisesRegex(ConfigError, "digest mismatch"):
            self._policy(plan, event)
        with self.assertRaisesRegex(ConfigError, "requires a pull request"):
            ci.verify_consumer_policy(self.root, plan, "workflow_dispatch", {},
                                      event_sha=self.head, repository_id=REPOSITORY_ID,
                                      source_ref="refs/heads/dev")

    def _policy(self, plan, event):
        return ci.verify_consumer_policy(
            self.root, plan, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _variant(self, paths, *, baseline_updates=None, draft=True):
        self._git("checkout", "--detach", self.base)
        base = self.base
        if baseline_updates:
            for name, text in baseline_updates.items():
                target = self.root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            base = self._commit("variant baseline")
        for name in paths:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as stream:
                stream.write("\n# candidate change\n")
        head = self._commit("variant candidate")
        self._git("checkout", "--detach", base)
        self._git("merge", "--no-ff", "--no-edit", head)
        merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", head)
        event = self._pr(draft=draft)
        event["pull_request"]["head"]["sha"] = head
        event["pull_request"]["base"]["sha"] = base
        return ci.plan_consumer(self.root, "pull_request", event, event_sha=merge,
                                repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _verify(self, plan, event):
        return ci.verify_consumer_plan(
            self.root, plan, "pull_request", event, event_sha=self.merge,
            repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _digest(self, plan):
        data = {key: value for key, value in plan.items() if key != "plan_sha256"}
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                         allow_nan=False).encode()).hexdigest()

    def _ignore(self, path):
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as stream:
            stream.write(f"\n/{path}\n")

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


class ConsumerExecutionAcceptance(ConsumerFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "run"

    def test_focused_library_executes_real_tests_and_retains_exclusions(self):
        event = self._pr()
        plan = self._plan(event)
        with patch.object(runner, "install_dependencies", autospec=True) as setup:
            result = self._run(plan, event)
        setup.assert_not_called()
        rows = self._verify_results(plan, result, "success")
        self.assertEqual(1, result["selected_count"])
        self.assertEqual({"project:lib:host-tests"}, {
            subject for subject, row in rows.items() if row["status"] == "success"})
        self.assertEqual(0, rows["project:lib:host-tests"]["exit_code"])
        self.assertEqual("skipped", self._read("setup.json")["status"])

    def test_focused_library_real_failure_records_actual_exit(self):
        source = (self.root / LIB_PATH).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({
            LIB_PATH: source.replace("return width * height", "return width + height"),
        }, draft=True)
        result = self._run(plan, event)
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual(1, result["selected_count"])
        self.assertEqual("failure", rows["project:lib:host-tests"]["status"])
        self.assertEqual(1, rows["project:lib:host-tests"]["exit_code"])

    def test_module_test_only_executes_real_module_tests(self):
        path = "modules/release/tests/test_snapshot.py"
        content = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate(
            {path: content + "\n# candidate test change\n"},
            draft=True, start=self.base)
        result = self._run(plan, event)
        rows = self._verify_results(plan, result, "success")
        self.assertEqual(1, result["selected_count"])
        self.assertEqual({"module:release"}, {
            subject for subject, row in rows.items() if row["status"] == "success"})
        self.assertEqual("skipped", self._read("setup.json")["status"])

    def test_ready_scope_runs_every_required_owner_despite_build_only_request(self):
        plan, event = self._policy_candidate({
            "fixtures/tool/root/build.yml": "schema: 1\nbranch: issue/work\ntasks: [build]\n",
        })
        responses = [None, subprocess.CalledProcessError(7, ["python"]),
                     FileNotFoundError("python"), None, None, None, None]
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True,
                             side_effect=responses) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",))
        self.assertEqual(self._expected_calls(), [
            (call.args[0], call.args[1], call.kwargs["cwd"])
            for call in run.call_args_list])
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual(7, result["selected_count"])
        self.assertEqual("success", rows["module:branch-cleanup"]["status"])
        self.assertEqual(7, rows["module:ci"]["exit_code"])
        self.assertEqual("PROCESS_START_ERROR", rows["module:merge-policy"]["result_reason"])
        self.assertIsNone(rows["module:merge-policy"]["exit_code"])
        self.assertEqual("success", rows["module:release"]["status"])
        self.assertEqual("success", rows["project:lib:host-tests"]["status"])
        self.assertEqual("success", rows["project:tool:host-tests"]["status"])
        self.assertEqual("success", self._read("setup.json")["status"])

    def test_shared_setup_failure_blocks_modules_but_not_host_checks(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        with patch.object(runner, "install_dependencies", autospec=True,
                          side_effect=subprocess.CalledProcessError(5, ["pip"])) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",))
        self.assertEqual(self._expected_calls()[-2:], [
            (call.args[0], call.args[1], call.kwargs["cwd"])
            for call in run.call_args_list])
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual(5, self._read("setup.json")["exit_code"])
        for module in MODULES:
            self.assertEqual("blocked", rows[f"module:{module}"]["status"])
            self.assertIsNone(rows[f"module:{module}"]["exit_code"])
        for project in ("lib", "tool"):
            self.assertEqual("success", rows[f"project:{project}:host-tests"]["status"])

    def test_empty_comparison_retains_exclusions_without_process_calls(self):
        plan, event = self._policy_candidate({}, draft=True, start=self.base)
        self.assertEqual([], plan["source"]["changed_paths"])
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        setup.assert_not_called()
        run.assert_not_called()
        rows = self._verify_results(plan, result, "success")
        self.assertEqual(0, result["selected_count"])
        self.assertEqual({"skipped"}, {row["status"] for row in rows.values()})

    def test_invalid_plan_policy_and_output_reject_before_execution(self):
        event = self._pr()
        plan = self._plan(event)
        weakened = copy.deepcopy(plan)
        weakened["host_checks"]["include"] = []
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            with self.assertRaisesRegex(ConfigError, "digest mismatch"):
                self._run(weakened, event)
            self.assertFalse(self.output.exists())
            with self.assertRaisesRegex(ConfigError, "outside the checkout"):
                self._run(plan, event, output=self.root / "build")
            self.assertFalse((self.root / "build").exists())
            self.output.mkdir()
            with self.assertRaisesRegex(ConfigError, "must be new"):
                self._run(plan, event)
            self.assertEqual([], list(self.output.iterdir()))
            self.output.rmdir()
            path = "fixtures/tool/root/ci.yml"
            config = (self.root / path).read_text(encoding="utf-8")
            candidate, changed_event = self._policy_candidate({
                path: config.replace("host_tests: true", "host_tests: false"),
            })
            with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
                self._run(candidate, changed_event)
            self.assertFalse(self.output.exists())
        setup.assert_not_called()
        run.assert_not_called()

    def test_source_change_during_execution_cannot_produce_completed_summary(self):
        event = self._pr()
        plan = self._plan(event)

        def mutate(*args, **kwargs):
            with (self.root / LIB_PATH).open("a", encoding="utf-8") as stream:
                stream.write("\n# unexpected source change\n")

        with patch.object(runner, "execute_python_tests", autospec=True,
                          side_effect=mutate) as run:
            with self.assertRaisesRegex(ConfigError, "clean checkout"):
                self._run(plan, event)
        run.assert_called_once()
        self.assertTrue((self.output / "consumer-plan.json").is_file())
        self.assertFalse((self.output / "consumer-result.json").exists())
        self.assertFalse((self.output / "checks/project/lib/result.json").exists())

    def test_isolated_execution_rejects_hidden_index_and_ignored_files(self):
        event = self._pr()
        plan = self._plan(event)
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            for flag in ("assume-unchanged", "skip-worktree"):
                with self.subTest(flag=flag):
                    self._git("update-index", "--" + flag, LIB_PATH)
                    try:
                        self.assertEqual("", self._git("status", "--porcelain"))
                        with self.assertRaisesRegex(ConfigError, "ordinary tracked index entries"):
                            self._run(plan, event)
                        self.assertFalse(self.output.exists())
                    finally:
                        self._git("update-index", "--no-" + flag, LIB_PATH)
            ignored = "fixtures/lib/root/tests/ignored.py"
            with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as stream:
                stream.write(f"\n/{ignored}\n")
            (self.root / ignored).write_text("import unittest\n", encoding="utf-8")
            self.assertEqual("", self._git("status", "--porcelain"))
            with self.assertRaisesRegex(ConfigError, "without ignored files"):
                self._run(plan, event)
            self.assertFalse(self.output.exists())
        setup.assert_not_called()
        run.assert_not_called()

    def test_index_state_change_during_execution_invalidates_completion(self):
        event = self._pr()
        plan = self._plan(event)

        def hide(*args, **kwargs):
            self._git("update-index", "--assume-unchanged", LIB_PATH)

        with patch.object(runner, "execute_python_tests", autospec=True,
                          side_effect=hide) as run:
            with self.assertRaisesRegex(ConfigError, "ordinary tracked index entries"):
                self._run(plan, event)
        run.assert_called_once()
        self.assertTrue((self.output / "consumer-plan.json").is_file())
        self.assertFalse((self.output / "consumer-result.json").exists())

    def test_empty_unittest_discovery_does_not_report_success(self):
        plan, event = self._policy_candidate({
            "fixtures/lib/root/tests/test_library.py": "import unittest\n",
        }, draft=True)
        result = self._run(plan, event)
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual("failure", rows["project:lib:host-tests"]["status"])
        self.assertNotEqual(0, rows["project:lib:host-tests"]["exit_code"])

    def test_hosted_cli_executes_exact_retained_plan_and_returns_actual_status(self):
        event = self._pr()
        plan = self._plan(event)
        completed = self._run_cli(plan, event)
        self.assertEqual(0, completed.returncode, completed.stderr)
        rows = self._verify_results(plan, self._read("consumer-result.json"), "success")
        self.assertEqual("success", rows["project:lib:host-tests"]["status"])

        self.output = self.output.with_name("failed-run")
        source = (self.root / LIB_PATH).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({
            LIB_PATH: source.replace("return width * height", "return width + height"),
        }, draft=True)
        completed = self._run_cli(plan, event)
        self.assertEqual(1, completed.returncode, completed.stderr)
        rows = self._verify_results(plan, self._read("consumer-result.json"), "failure")
        self.assertEqual(1, rows["project:lib:host-tests"]["exit_code"])

    def test_hosted_cli_rejects_invalid_context_plan_and_arguments(self):
        event = self._pr()
        plan = self._plan(event)
        altered = copy.deepcopy(plan)
        altered["host_checks"]["include"] = []
        completed = self._run_cli(altered, event)
        self.assertNotEqual(0, completed.returncode)
        self.assertIn("digest mismatch", completed.stderr)
        self.assertFalse(self.output.exists())
        completed = self._run_cli(plan, event, variables={"GITHUB_REPOSITORY_ID": "invalid"})
        self.assertNotEqual(0, completed.returncode)
        self.assertIn("invalid hosted repository ID", completed.stderr)
        self.assertFalse(self.output.exists())
        completed = self._run_cli(plan, event, extra=["--project", "lib"])
        self.assertNotEqual(0, completed.returncode)
        self.assertIn("--run-consumer requires --request and --output only", completed.stderr)
        self.assertFalse(self.output.exists())

    def _run_cli(self, plan, event, *, variables=None, extra=()):
        request = self.output.parent / "request.json"
        event_path = self.output.parent / "event.json"
        request.write_text(json.dumps(plan), encoding="utf-8")
        event_path.write_text(json.dumps(event), encoding="utf-8")
        env = dict(os.environ, GITHUB_EVENT_PATH=str(event_path),
                   GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.policy_event_sha,
                   GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                   PYTHONDONTWRITEBYTECODE="1")
        env.update(variables or {})
        args = [sys.executable, "-m", "cad_reference_ci.ci",
                "--root", str(self.root), "--run-consumer",
                "--request", str(request), "--output", str(self.output), *extra]
        return subprocess.run(args, cwd=self.root, env=env, text=True, capture_output=True)

    def _run(self, plan, event, *, output=None):
        return ci.run_consumer(
            self.root, plan, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF, output=output or self.output)

    def _read(self, path):
        return json.loads((self.output / path).read_text(encoding="utf-8"))

    def _verify_results(self, plan, result, conclusion):
        self.assertEqual(plan, self._read("consumer-plan.json"))
        self.assertEqual(result, self._read("consumer-result.json"))
        self.assertEqual(conclusion, result["conclusion"])
        policy_receipt = self._read("policy.json")
        identity = {"source_sha": plan["source"]["checkout_sha"],
                    "plan_sha256": plan["plan_sha256"],
                    "policy_target_sha": plan["source"]["target_sha"]}
        self.assertEqual(identity["plan_sha256"], policy_receipt["plan_sha256"])
        self.assertEqual(identity["policy_target_sha"], policy_receipt["target_sha"])
        for record in (result, self._read("setup.json")):
            for field, value in identity.items():
                self.assertEqual(value, record[field])
            self.assertGreaterEqual(record["elapsed_seconds"], 0)
        expected = {row["subject"]: row for row in plan["modules"]["decisions"]}
        expected.update({f"project:{row['project']}:host-tests": row
                         for row in plan["host_checks"]["decisions"]})
        receipts = {}
        for reference in result["checks"]:
            subject = reference["subject"]
            row = self._read(reference["receipt"])
            self.assertEqual(subject, row["subject"])
            self.assertEqual(reference["status"], row["status"])
            self.assertEqual(expected[subject]["selected"], row["selected"])
            self.assertEqual(expected[subject]["reason"], row["selection_reason"])
            for field, value in identity.items():
                self.assertEqual(value, row[field])
            self.assertGreaterEqual(row["elapsed_seconds"], 0)
            if not row["selected"]:
                self.assertEqual("skipped", row["status"])
                self.assertIsNone(row["exit_code"])
                self.assertEqual(0, row["elapsed_seconds"])
            self.assertNotIn(subject, receipts)
            receipts[subject] = row
        self.assertEqual(set(expected), set(receipts))
        return receipts

    def _expected_calls(self):
        expected = [(self.root / "modules" / name / "src",
                     self.root / "modules" / name / "tests", self.root)
                    for name in MODULES]
        for name in ("lib", "tool"):
            root = self.root / "fixtures" / name / "root"
            expected.append((root / "src", root / "tests", root))
        return expected
