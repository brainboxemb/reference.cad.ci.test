"""Verify the installed consumer planner and PR policy gate."""

import copy
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cad_model_merge_policy import policy
from cad_reference_ci import ci, runner
from cad_reference_ci.roots import ConfigError

from consumer_fixture import ConsumerFixture, LIB_PATH, MODULES, PR_REF, REPOSITORY_ID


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

    def test_execution_inputs_are_resolved_in_the_retained_plan(self):
        def check(subject, root, cwd, requires=()):
            return {"subject": subject, "cwd": cwd,
                    "source": root + "/src", "tests": root + "/tests",
                    "requires": list(requires)}

        lib = check("project:lib:host-tests", "fixtures/lib/root", "fixtures/lib/root")
        tool = check("project:tool:host-tests", "fixtures/tool/root", "fixtures/tool/root")
        modules = [check(f"module:{name}", f"modules/{name}", ".",
                         ("module-setup",) if name in ("branch-cleanup", "ci") else ())
                   for name in MODULES]
        runtime = {"implementation": sys.implementation.name,
                   "python_version": platform.python_version(),
                   "cache_tag": sys.implementation.cache_tag,
                   "platform": sys.platform, "machine": platform.machine()}
        draft = self._plan(self._pr())
        self.assertEqual({"scheduler": "local", "fail_fast": False,
                          "runtime": runtime, "timeouts": {"setup_seconds": 180, "check_seconds": 120},
                          "dependencies": [], "checks": [lib]}, draft["execution"])
        ready = self._plan(self._pr(draft=False))
        self.assertEqual({"scheduler": "local", "fail_fast": False,
                          "runtime": runtime, "timeouts": {"setup_seconds": 180, "check_seconds": 120},
                          "dependencies": ["PyYAML==6.0.2"],
                          "checks": modules + [lib, tool]}, ready["execution"])
        focused = self._variant(["modules/release/tests/test_snapshot.py"])
        self.assertEqual({"scheduler": "local", "fail_fast": False,
                          "runtime": runtime, "timeouts": {"setup_seconds": 180, "check_seconds": 120},
                          "dependencies": [], "checks": [modules[3]]},
                         focused["execution"])
        empty, _ = self._policy_candidate({}, draft=True, start=self.base)
        self.assertEqual({"scheduler": "local", "fail_fast": False,
                          "runtime": runtime, "timeouts": {"setup_seconds": 180, "check_seconds": 120},
                          "dependencies": [], "checks": []}, empty["execution"])

    def test_malformed_dependency_request_rejects_planning(self):
        path = "modules/release/pyproject.toml"
        for value in ('"--extra-index-url=https://example.invalid"', '"PyYAML"',
                      '[1]', '[""]', '[" PyYAML"]'):
            with self.subTest(value=value):
                content = '[project]\nname = "release"\nversion = "1.0"\ndependencies = ' + value + "\n"
                with self.assertRaisesRegex(ConfigError, "invalid Python dependency request"):
                    self._policy_candidate({path: content})

    def test_execution_inputs_cannot_be_changed_with_a_recomputed_digest(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        for field in ("cwd", "source", "tests", "dependencies", "requires",
                      "scheduler", "fail_fast", "runtime", "timeouts", "order"):
            with self.subTest(field=field):
                altered = copy.deepcopy(plan)
                execution = altered["execution"]
                if field in ("cwd", "source", "tests"):
                    execution["checks"][0][field] = "fixtures/tool/root"
                elif field == "requires":
                    execution["checks"][0][field] = []
                elif field == "dependencies":
                    execution[field] = []
                elif field == "runtime":
                    execution[field]["python_version"] = "0.0.0"
                elif field == "timeouts":
                    execution[field]["check_seconds"] = 1
                elif field == "scheduler":
                    execution[field] = "local-parallel"
                elif field == "fail_fast":
                    execution[field] = True
                else:
                    execution["checks"].reverse()
                altered["plan_sha256"] = self._digest(altered)
                with self.assertRaisesRegex(ConfigError, "differs from exact event"):
                    self._verify(altered, event)

    def test_retained_plan_is_bound_to_the_validated_event_ref(self):
        event = self._pr()
        plan = self._plan(event)
        self.assertEqual(PR_REF, plan["source"]["event_ref"])
        other = copy.deepcopy(event)
        number = event["number"] + 1
        other["number"] = other["pull_request"]["number"] = number
        ref = f"refs/pull/{number}/merge"
        actual = ci.plan_consumer(self.root, "pull_request", other, event_sha=self.merge,
                                  repository_id=REPOSITORY_ID, source_ref=ref)
        self.assertEqual(ref, actual["source"]["event_ref"])
        self.assertNotEqual(plan["plan_sha256"], actual["plan_sha256"])
        with self.assertRaisesRegex(ConfigError, "differs from exact event"):
            ci.verify_consumer_plan(self.root, plan, "pull_request", other,
                                    event_sha=self.merge, repository_id=REPOSITORY_ID,
                                    source_ref=ref)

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

    def test_pr_review_rejects_non_pr_and_policy_gate_rejects_tampered_plan(self):
        event = self._pr()
        plan = self._plan(event)
        plan["scope"] = "full"
        with self.assertRaisesRegex(ConfigError, "digest mismatch"):
            self._policy(plan, event)
        with self.assertRaisesRegex(ConfigError, "requires a pull request"):
            ci.review_consumer_policy(self.root, plan, "workflow_dispatch", {},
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
