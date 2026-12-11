"""Verify actual isolated consumer execution and retained owner results."""

import copy
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cad_reference_ci import ci, runner
from cad_reference_ci.roots import ConfigError

from consumer_fixture import CONSUMER, ConsumerFixture, LIB_PATH, MODULES, PR_REF, REPOSITORY_ID


class ConsumerExecutionAcceptance(ConsumerFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "run"

    def test_approved_policy_change_executes_and_requires_same_review_for_verification(self):
        path = "ci.yml"
        plan, event = self._policy_candidate({
            path: (self.root / path).read_text() + "\n# approved policy change\n",
        })
        inputs = {"event_sha": self.policy_event_sha,
                  "repository_id": REPOSITORY_ID, "source_ref": PR_REF}
        report = ci.review_consumer_policy(
            self.root, plan, "pull_request", event, **inputs)
        approval = hashlib.sha256(json.dumps(
            report, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        self.assertFalse(report["unchanged"])
        original = runner.execute_python_tests

        def execute(source, tests, *, cwd, timeout):
            if cwd != self.root:
                original(source, tests, cwd=cwd, timeout=timeout)

        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True,
                             side_effect=execute) as run:
            result = ci.run_consumer(
                self.root, plan, "pull_request", event, output=self.output,
                approved_policy_sha256=approval, **inputs)
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
        self.assertEqual(self._expected_calls(), [
            (call.args[0], call.args[1], call.kwargs["cwd"])
            for call in run.call_args_list])
        self.assertEqual("success", result["conclusion"])
        self.assertEqual(7, result["selected_count"])
        self.assertEqual(approval, self._read("policy.json")["approved_policy_sha256"])
        with patch.object(runner, "execute_python_tests", autospec=True) as run:
            self.assertEqual(result, ci.verify_consumer_result(
                self.root, plan, "pull_request", event, output=self.output,
                approved_policy_sha256=approval, **inputs))
            for invalid in (None, "0" * 64):
                with self.subTest(invalid=invalid), self.assertRaises(ConfigError):
                    ci.verify_consumer_result(
                        self.root, plan, "pull_request", event, output=self.output,
                        approved_policy_sha256=invalid, **inputs)
        run.assert_not_called()

    def test_policy_approval_rejects_stale_unnecessary_and_draft_requests(self):
        path = "ci.yml"
        plan, event = self._policy_candidate({
            path: (self.root / path).read_text() + "\n# proposed policy\n",
        })
        inputs = {"event_sha": self.policy_event_sha,
                  "repository_id": REPOSITORY_ID, "source_ref": PR_REF}
        report = ci.review_consumer_policy(
            self.root, plan, "pull_request", event, **inputs)
        approval = hashlib.sha256(json.dumps(
            report, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            for invalid in (None, "", "0" * 64, True, 123, []):
                with self.subTest(invalid=invalid), self.assertRaises(ConfigError):
                    ci.run_consumer(
                        self.root, plan, "pull_request", event, output=self.output,
                        approved_policy_sha256=invalid, **inputs)
            draft = copy.deepcopy(event)
            draft["action"] = "converted_to_draft"
            draft["pull_request"]["draft"] = True
            draft_plan = ci.plan_consumer(self.root, "pull_request", draft, **inputs)
            draft_report = ci.review_consumer_policy(
                self.root, draft_plan, "pull_request", draft, **inputs)
            draft_approval = hashlib.sha256(json.dumps(
                draft_report, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            with self.assertRaisesRegex(ConfigError, "Ready full-scope"):
                ci.run_consumer(
                    self.root, draft_plan, "pull_request", draft, output=self.output,
                    approved_policy_sha256=draft_approval, **inputs)
            next_plan, next_event = self._policy_candidate({
                path: (self.root / path).read_text() + "\n# subsequent change\n",
            })
            inputs["event_sha"] = self.policy_event_sha
            with self.assertRaisesRegex(ConfigError, "exact review"):
                ci.run_consumer(
                    self.root, next_plan, "pull_request", next_event, output=self.output,
                    approved_policy_sha256=approval, **inputs)
            self._git("checkout", "--detach", self.base)
            (self.root / path).write_text(
                (self.root / path).read_text() + "\n# advanced target\n", encoding="utf-8")
            target = self._commit("advance target policy")
            self._git("checkout", "--detach", next_plan["source"]["source_sha"])
            changed_target = copy.deepcopy(next_event)
            changed_target["pull_request"]["base"]["sha"] = target
            target_plan = ci.plan_consumer(
                self.root, "pull_request", changed_target, **inputs)
            with self.assertRaisesRegex(ConfigError, "exact review"):
                ci.run_consumer(
                    self.root, target_plan, "pull_request", changed_target,
                    output=self.output, approved_policy_sha256=approval, **inputs)
            self._git("checkout", "--detach", self.head)
            with self.assertRaisesRegex(ConfigError, "unnecessary"):
                ci.run_consumer(
                    self.root, self._plan(self._pr(draft=False)), "pull_request",
                    self._pr(draft=False), output=self.output, event_sha=self.merge,
                    repository_id=REPOSITORY_ID, source_ref=PR_REF,
                    approved_policy_sha256=approval)
            permanent, permanent_inputs = self._permanent_event("push", "dev", self.base)
            permanent_plan = ci.plan_consumer(
                self.root, "push", permanent, **permanent_inputs)
            with self.assertRaisesRegex(ConfigError, "permanent event"):
                ci.run_consumer(
                    self.root, permanent_plan, "push", permanent, output=self.output,
                    approved_policy_sha256=approval, **permanent_inputs)
        setup.assert_not_called()
        run.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_permanent_events_execute_full_scope_and_verify_completed_result(self):
        (self.root / "fixtures/tool/root/build.yml").write_text(
            "schema: 1\nbranch: issue/work\ntasks: [build]\n", encoding="utf-8")
        self.head = self._commit("stale temporary build request")
        for event_name, branch, before in (
                ("push", "main", self.base),
                ("push", "dev", "0" * 40),
                ("push", "exp", self.head),
                ("workflow_dispatch", "main", None),
                ("workflow_dispatch", "dev", None),
                ("workflow_dispatch", "exp", None)):
            with self.subTest(event=event_name, branch=branch):
                event, inputs = self._permanent_event(event_name, branch, before)
                plan = ci.plan_consumer(self.root, event_name, event, **inputs)
                self.assertEqual("full", plan["scope"])
                tool = next(row for row in plan["host_checks"]["decisions"]
                            if row["project"] == "tool")
                self.assertEqual("STALE_REQUEST", tool["request_status"])
                self.assertTrue(tool["required"])
                self.assertFalse(tool["requested_host_test"])
                self.assertTrue(tool["selected"])
                expected_paths = ["ci.yml"]
                expected_paths.extend(f"fixtures/{name}/root/ci.yml"
                                      for name in ("lib", "tool", "cad", "minimal"))
                for name in MODULES:
                    expected_paths.extend(f"modules/{name}/{file}"
                                          for file in ("ci.yml", "pyproject.toml"))
                expected_policy = {"target_sha": None, "source_sha": self.head,
                                   "basis": "permanent-event",
                                   "plan_sha256": plan["plan_sha256"],
                                   "verified_paths": sorted(expected_paths)}
                self.assertEqual([{"module": name} for name in MODULES],
                                 plan["modules"]["include"])
                self.assertEqual([{"project": "lib"}, {"project": "tool"}],
                                 plan["host_checks"]["include"])
                output = self.output.parent / f"{event_name}-{branch}"
                original = runner.execute_python_tests

                def execute(source, tests, *, cwd, timeout):
                    if cwd != self.root and branch == "dev":
                        original(source, tests, cwd=cwd, timeout=timeout)

                with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                        patch.object(runner, "execute_python_tests", autospec=True,
                                     side_effect=execute) as run:
                    result = ci.run_consumer(self.root, plan, event_name, event,
                                             output=output, **inputs)
                setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
                self.assertEqual(self._expected_calls(), [
                    (call.args[0], call.args[1], call.kwargs["cwd"])
                    for call in run.call_args_list])
                self.output = output
                self.assertEqual(expected_policy, self._read("policy.json"))
                self.assertEqual(7, result["selected_count"])
                rows = self._verify_results(plan, result, "success")
                self.assertEqual("success", rows["project:lib:host-tests"]["status"])
                self.assertEqual("success", rows["project:tool:host-tests"]["status"])
                with patch.object(runner, "execute_python_tests", autospec=True) as run:
                    self.assertEqual(result, ci.verify_consumer_result(
                        self.root, plan, event_name, event, output=output, **inputs))
                run.assert_not_called()

    def test_permanent_event_cannot_reuse_plan_or_bypass_pr_policy(self):
        event, inputs = self._permanent_event("push", "dev", self.base)
        plan = ci.plan_consumer(self.root, "push", event, **inputs)
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            for name, other, context in (
                    ("workflow_dispatch", {"repository": {"id": REPOSITORY_ID},
                                           "ref": "dev"}, inputs),
                    ("push", {**event, "ref": "refs/heads/main"},
                     {**inputs, "source_ref": "refs/heads/main"}),
                    ("push", {**event, "ref": "refs/heads/issue/work"},
                     {**inputs, "source_ref": "refs/heads/issue/work"}),
                    ("push", {**event, "after": self.base}, inputs)):
                with self.subTest(name=name, context=context), self.assertRaises(ConfigError):
                    ci.run_consumer(self.root, plan, name, other, output=self.output,
                                    **context)
            with self.assertRaises(ConfigError):
                ci.run_consumer(self.root, plan, "pull_request", self._pr(),
                                event_sha=self.merge, repository_id=REPOSITORY_ID,
                                source_ref=PR_REF, output=self.output)
            with self.assertRaisesRegex(ConfigError, "requires a pull request"):
                ci.review_consumer_policy(self.root, plan, "push", event, **inputs)
        setup.assert_not_called()
        run.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_focused_library_executes_real_tests_and_retains_exclusions(self):
        event = self._pr()
        plan = self._plan(event)
        retained = os.environ.get("CONSUMER_EXECUTION_OUTPUT")
        if retained:
            self.output = Path(retained).resolve() / "focused-library"
        with patch.object(runner, "install_dependencies", autospec=True) as setup:
            result = self._run(plan, event)
        setup.assert_not_called()
        rows = self._verify_results(plan, result, "success")
        self.assertEqual(1, result["selected_count"])
        self.assertEqual({"project:lib:host-tests"}, {
            subject for subject, row in rows.items() if row["status"] == "success"})
        self.assertEqual(0, rows["project:lib:host-tests"]["exit_code"])
        self.assertEqual("skipped", self._read("setup.json")["status"])
        self.assertEqual(result, self._verify_completed(plan, event))
        if retained:
            identity = {
                "schema": 1, "kind": "consumer-execution-example",
                "test_repository_sha": os.environ["EXPECTED_SOURCE_SHA"],
                "reference_sha": os.environ["CONSUMER_EXECUTION_REFERENCE_SHA"],
                "fixture_checkout_sha": self.head,
                "fixture_tree_sha": self._git("rev-parse", "HEAD^{tree}"),
                "fixture_target_sha": self.base,
            }
            with (self.output.parent / "fixture-identity.json").open("x", encoding="utf-8") as stream:
                json.dump(identity, stream, indent=2, sort_keys=True)
                stream.write("\n")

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
        self.assertEqual(result, self._verify_completed(plan, event))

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
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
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
        self.assertEqual(plan["execution"]["dependencies"], self._read("setup.json")["dependencies"])

    def test_shared_setup_failure_blocks_only_dependent_owners(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        with patch.object(runner, "install_dependencies", autospec=True,
                          side_effect=subprocess.CalledProcessError(5, ["pip"])) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
        self.assertEqual(self._expected_calls()[2:], [
            (call.args[0], call.args[1], call.kwargs["cwd"])
            for call in run.call_args_list])
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual(5, self._read("setup.json")["exit_code"])
        for module in ("branch-cleanup", "ci"):
            self.assertEqual("blocked", rows[f"module:{module}"]["status"])
            self.assertIsNone(rows[f"module:{module}"]["exit_code"])
            self.assertEqual("MODULE_SETUP_FAILED", rows[f"module:{module}"]["result_reason"])
        for module in ("merge-policy", "release", "run-evidence"):
            self.assertEqual("success", rows[f"module:{module}"]["status"])
            self.assertEqual(0, rows[f"module:{module}"]["exit_code"])
        for project in ("lib", "tool"):
            self.assertEqual("success", rows[f"project:{project}:host-tests"]["status"])
        self.assertEqual(result, self._verify_completed(plan, event))

    def test_process_watchdog_records_timeout_and_continues_independent_work(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        self.assertEqual({"setup_seconds": 180, "check_seconds": 120},
                         plan["execution"]["timeouts"])
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True,
                             side_effect=[None, subprocess.TimeoutExpired(["python"], 120),
                                          None, None, None, None, None]) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
        self.assertEqual(7, run.call_count)
        self.assertTrue(all(call.kwargs["timeout"] == 120 for call in run.call_args_list))
        rows = self._verify_results(plan, result, "failure")
        timed_out = rows["module:ci"]
        self.assertEqual(("failure", None, "PROCESS_TIMEOUT"),
                         (timed_out["status"], timed_out["exit_code"], timed_out["result_reason"]))
        self.assertEqual("success", rows["project:tool:host-tests"]["status"])
        self.assertEqual(result, self._verify_completed(plan, event))

    def test_setup_watchdog_blocks_only_dependent_owners(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        with patch.object(runner, "install_dependencies", autospec=True,
                          side_effect=subprocess.TimeoutExpired(["pip"], 180)) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
        self.assertEqual(5, run.call_count)
        rows = self._verify_results(plan, result, "failure")
        outcome = self._read("setup.json")
        self.assertEqual(("failure", None, "PROCESS_TIMEOUT"),
                         (outcome["status"], outcome["exit_code"], outcome["result_reason"]))
        for name in ("branch-cleanup", "ci"):
            self.assertEqual("blocked", rows[f"module:{name}"]["status"])
        self.assertEqual("success", rows["module:release"]["status"])
        self.assertEqual("success", rows["project:lib:host-tests"]["status"])
        self.assertEqual(result, self._verify_completed(plan, event))

    def test_focused_dependency_owner_sets_up_once_and_blocks_on_failure(self):
        path = "modules/ci/tests/test_ci.py"
        content = (self.root / path).read_text(encoding="utf-8")
        plan, event = self._policy_candidate(
            {path: content + "\n# focused module test change\n"}, draft=True, start=self.base)
        self.assertEqual(["PyYAML==6.0.2"], plan["execution"]["dependencies"])
        self.assertEqual([{"subject": "module:ci", "cwd": ".",
                           "source": "modules/ci/src", "tests": "modules/ci/tests",
                           "requires": ["module-setup"]}], plan["execution"]["checks"])
        with patch.object(runner, "install_dependencies", autospec=True,
                          side_effect=subprocess.CalledProcessError(5, ["pip"])) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        setup.assert_called_once_with(("PyYAML==6.0.2",), timeout=180)
        run.assert_not_called()
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual("blocked", rows["module:ci"]["status"])
        self.assertEqual(1, result["selected_count"])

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

    def test_executor_consumes_retained_inputs_without_resolving_owners_again(self):
        event = self._pr(draft=False)
        plan = self._plan(event)
        # Verification may resolve once. Execution must use the verified data.
        original = runner.resolve_dependencies
        with patch.object(runner, "resolve_dependencies", wraps=original) as resolve, \
                patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        resolve.assert_called_once()
        setup.assert_called_once_with(tuple(plan["execution"]["dependencies"]), timeout=180)
        self.assertEqual(self._expected_calls(), [
            (call.args[0], call.args[1], call.kwargs["cwd"])
            for call in run.call_args_list])
        self.assertTrue(all(call.kwargs["timeout"] == 120 for call in run.call_args_list))
        self._verify_results(plan, result, "success")

    def test_runtime_mismatch_rejects_before_setup_and_during_execution(self):
        event = self._pr()
        plan = self._plan(event)
        machine = platform.machine()
        alternate = machine + "-changed"
        with patch.object(platform, "machine", return_value=alternate), \
                patch.object(runner, "install_dependencies", autospec=True) as setup, \
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            with self.assertRaisesRegex(ConfigError, "differs from exact event"):
                self._run(plan, event)
        setup.assert_not_called()
        run.assert_not_called()
        self.assertFalse(self.output.exists())

        changed = False

        def observed_machine():
            return alternate if changed else machine

        def change_runtime(*args, **kwargs):
            nonlocal changed
            changed = True

        with patch.object(platform, "machine", side_effect=observed_machine), \
                patch.object(runner, "execute_python_tests", autospec=True,
                             side_effect=change_runtime) as run:
            with self.assertRaisesRegex(ConfigError, "runtime changed during execution"):
                self._run(plan, event)
        run.assert_called_once()
        self.assertTrue((self.output / "consumer-plan.json").is_file())
        self.assertFalse((self.output / "consumer-result.json").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX process-group interruption")
    def test_real_cli_interruption_leaves_no_completed_evidence(self):
        path = "fixtures/lib/root/tests/test_library.py"
        source = (
            "import os\n"
            "from pathlib import Path\n"
            "import time\n"
            "import unittest\n"
            "class Waiting(unittest.TestCase):\n"
            "    def test_wait(self):\n"
            "        Path(os.environ['CANCEL_STARTED']).write_text('started')\n"
            "        time.sleep(30)\n"
        )
        plan, event = self._policy_candidate({path: source}, draft=True)
        started = self.output.parent / "cancel-started"
        request = self.output.parent / "plan.json"
        request.write_text(json.dumps(plan), encoding="utf-8")
        env = self._trusted_env(event, CANCEL_STARTED=str(started))
        process = subprocess.Popen(
            [sys.executable, "-P", "-m", "cad_reference_ci.ci",
             "--root", str(self.root), "--run-consumer", "--request", str(request),
             "--output", str(self.output)],
            cwd=self.output.parent, env=env, start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(started.exists(), "selected test did not start")
            self.assertIsNone(process.poll())
            os.killpg(process.pid, signal.SIGTERM)
            self.assertEqual(-signal.SIGTERM, process.wait(timeout=5))
        finally:
            # Reap the parent and remove any remaining child in this test-only group.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        for name in ("consumer-plan.json", "policy.json", "setup.json"):
            self.assertTrue((self.output / name).is_file())
        self.assertFalse((self.output / "consumer-result.json").exists())
        self.assertFalse((self.output / "checks/project/lib/result.json").exists())
        with self.assertRaises(ConfigError):
            self._verify_completed(plan, event)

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

    def test_separate_cli_handoff_uses_trusted_imports_and_real_retained_plan(self):
        self._git("checkout", "--detach", self.base)
        sentinel = self.output.parent / "candidate-imported.txt"
        shadow = (
            "import os\n"
            "from pathlib import Path\n"
            "Path(os.environ['SHADOW_SENTINEL']).write_text('candidate imported')\n"
            "raise RuntimeError('candidate shadow import')\n"
        )
        for name in ("cad_reference_ci/__init__.py", "cad_model_merge_policy/__init__.py",
                     "yaml.py", "sitecustomize.py"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(shadow, encoding="utf-8")
        base = self._commit("candidate root contains shadow imports")
        with (self.root / LIB_PATH).open("a", encoding="utf-8") as stream:
            stream.write("\n# candidate library change\n")
        head = self._commit("focused library change")
        self._git("checkout", "--detach", base)
        self._git("merge", "--no-ff", "--no-edit", head)
        self.policy_event_sha = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", head)
        event = self._pr()
        event["pull_request"]["base"]["sha"] = base
        event["pull_request"]["head"]["sha"] = head
        env = self._trusted_env(event, SHADOW_SENTINEL=str(sentinel))
        request = self.output.parent / "plan.json"

        completed = self._trusted_cli(env, "--plan-consumer", "--output", str(request))
        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertEqual("", completed.stdout)
        self.assertEqual("", completed.stderr)
        raw = request.read_bytes()
        plan = json.loads(raw)
        expected = ci.plan_consumer(
            self.root, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF)
        self.assertEqual(expected, plan)
        self.assertEqual([LIB_PATH], plan["source"]["changed_paths"])
        self.assertFalse(sentinel.exists())

        reviewed = self._trusted_cli(env, "--review-consumer-policy", "--request", str(request))
        self.assertEqual(0, reviewed.returncode, reviewed.stderr)
        self.assertTrue(json.loads(reviewed.stdout)["unchanged"])
        self.assertEqual("", reviewed.stderr)
        self.assertFalse(sentinel.exists())

        executed = self._trusted_cli(env, "--run-consumer", "--request", str(request),
                                     "--output", str(self.output))
        self.assertEqual(0, executed.returncode, executed.stderr)
        rows = self._verify_results(plan, self._read("consumer-result.json"), "success")
        self.assertEqual("success", rows["project:lib:host-tests"]["status"])
        self.assertEqual(1, self._read("consumer-result.json")["selected_count"])
        self.assertEqual(raw, request.read_bytes())
        verified = self._trusted_cli(env, "--verify-consumer-result", "--request", str(request),
                                     "--evidence", str(self.output))
        self.assertEqual(0, verified.returncode, verified.stderr)
        self.assertEqual(self._read("consumer-result.json"), json.loads(verified.stdout))
        self.assertFalse(sentinel.exists())

    def test_plan_file_handoff_rejects_reuse_inside_checkout_and_invalid_context(self):
        event = self._pr()
        env = self._trusted_env(event)
        request = self.output.parent / "plan.json"
        request.write_text("existing output", encoding="utf-8")
        result = self._trusted_cli(env, "--plan-consumer", "--output", str(request))
        self.assertNotEqual(0, result.returncode)
        self.assertIn("new and outside the checkout", result.stderr)
        self.assertEqual("existing output", request.read_text())
        inside = self.root / "plan.json"
        result = self._trusted_cli(env, "--plan-consumer", "--output", str(inside))
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(inside.exists())

        absent = self.output.parent / "absent.json"
        link = self.output.parent / "link.json"
        link.symlink_to(absent)
        result = self._trusted_cli(env, "--plan-consumer", "--output", str(link))
        self.assertNotEqual(0, result.returncode)
        self.assertIn("must not be a symlink", result.stderr)
        self.assertFalse(absent.exists())
        invalid = dict(env, GITHUB_REPOSITORY_ID="invalid")
        result = self._trusted_cli(invalid, "--plan-consumer", "--output", str(absent))
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(absent.exists())
        result = self._trusted_cli(env, "--plan-changes", "--output", str(absent))
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(absent.exists())
        self.assertEqual("", self._git("status", "--porcelain"))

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

    def test_single_consumer_cli_runs_focused_success_and_failure(self):
        event = self._pr()
        plan = self._plan(event)
        env = self._trusted_env(event)
        completed = self._trusted_cli(env, "--consumer", "--output", str(self.output))
        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertEqual(plan, self._read("consumer-plan.json"))
        result = self._read("consumer-result.json")
        self.assertEqual(result, json.loads(completed.stdout))
        self.assertEqual(result, self._verify_completed(plan, event))
        rows = self._verify_results(plan, result, "success")
        self.assertEqual("success", rows["project:lib:host-tests"]["status"])
        repeated = self._trusted_cli(env, "--consumer", "--output", str(self.output))
        self.assertNotEqual(0, repeated.returncode)
        self.assertEqual(result, self._read("consumer-result.json"))

        self.output = self.output.with_name("failed-consumer")
        source = (self.root / LIB_PATH).read_text(encoding="utf-8")
        plan, event = self._policy_candidate({
            LIB_PATH: source.replace("return width * height", "return width + height"),
        }, draft=True)
        completed = self._trusted_cli(self._trusted_env(event), "--consumer",
                                      "--output", str(self.output))
        self.assertEqual(1, completed.returncode, completed.stderr)
        self.assertEqual(plan, self._read("consumer-plan.json"))
        result = self._read("consumer-result.json")
        self.assertEqual(result, self._verify_completed(plan, event))
        rows = self._verify_results(plan, result, "failure")
        self.assertEqual(1, rows["project:lib:host-tests"]["exit_code"])

    def test_single_consumer_cli_rejects_policy_context_and_conflicting_arguments(self):
        event = self._pr()
        env = self._trusted_env(event)
        for arguments, context in (
                (["--consumer"], env),
                (["--consumer", "--output", str(self.output), "--project", "lib"], env),
                (["--consumer", "--output", str(self.output), "--request", "plan.json"], env),
                (["--consumer", "--output", str(self.output)],
                 dict(env, GITHUB_REPOSITORY_ID="invalid"))):
            with self.subTest(arguments=arguments):
                completed = self._trusted_cli(context, *arguments)
                self.assertNotEqual(0, completed.returncode)
                self.assertFalse(self.output.exists())

        _, event = self._policy_candidate({
            "ci.yml": (self.root / "ci.yml").read_text() + "\n# proposed policy\n",
        })
        completed = self._trusted_cli(self._trusted_env(event), "--consumer",
                                      "--output", str(self.output))
        self.assertNotEqual(0, completed.returncode)
        self.assertIn("unapproved durable policy change", completed.stderr)
        self.assertFalse(self.output.exists())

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

    def test_completed_result_verifier_rejects_damaged_or_inconsistent_records(self):
        event = self._pr()
        plan = self._plan(event)
        with patch.object(runner, "execute_python_tests", autospec=True) as run:
            result = self._run(plan, event)
        run.assert_called_once()
        summary = self.output / "consumer-result.json"
        receipt = self.output / "checks/project/lib/result.json"
        original_summary, original_receipt = summary.read_bytes(), receipt.read_bytes()
        with patch.object(runner, "execute_python_tests", autospec=True) as run, \
                patch.object(runner, "install_dependencies", autospec=True) as setup:
            self.assertEqual(result, self._verify_completed(plan, event))
            for mode in ("missing", "extra", "modified", "symlink", "wrong-status",
                         "wrong-code", "wrong-time", "wrong-identity", "wrong-aggregate",
                         "missing-summary"):
                with self.subTest(mode=mode):
                    try:
                        if mode == "missing":
                            receipt.unlink()
                        elif mode == "extra":
                            (self.output / "extra.json").write_text("{}")
                        elif mode == "modified":
                            receipt.write_bytes(original_receipt + b"\n")
                        elif mode == "symlink":
                            receipt.unlink()
                            receipt.symlink_to(self.output / "policy.json")
                        elif mode == "missing-summary":
                            summary.unlink()
                        elif mode == "wrong-aggregate":
                            changed = copy.deepcopy(result)
                            changed["conclusion"] = "failure"
                            summary.write_text(json.dumps(changed))
                        else:
                            row = json.loads(original_receipt)
                            if mode == "wrong-status":
                                row.update(status="skipped", exit_code=None, elapsed_seconds=0.0,
                                           result_reason="NOT_SELECTED")
                            elif mode == "wrong-code":
                                row["exit_code"] = 1
                            elif mode == "wrong-time":
                                row["elapsed_seconds"] = -1
                            else:
                                row["plan_sha256"] = "0" * 64
                            data = json.dumps(row).encode()
                            receipt.write_bytes(data)
                            changed = copy.deepcopy(result)
                            changed["evidence"]["checks/project/lib/result.json"] = {
                                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                            }
                            if mode == "wrong-status":
                                for check in changed["checks"]:
                                    if check["subject"] == "project:lib:host-tests":
                                        check["status"] = "skipped"
                            summary.write_text(json.dumps(changed))
                        with self.assertRaises(ConfigError):
                            self._verify_completed(plan, event)
                    finally:
                        if receipt.is_symlink():
                            receipt.unlink()
                        receipt.write_bytes(original_receipt)
                        summary.write_bytes(original_summary)
                        (self.output / "extra.json").unlink(missing_ok=True)
            self.assertEqual(result, self._verify_completed(plan, event))
            with self.assertRaises(ConfigError):
                self._verify_completed(plan, self._pr(draft=False))
        run.assert_not_called()
        setup.assert_not_called()

    def test_missing_changed_or_extra_receipts_prevent_completed_result(self):
        event = self._pr()
        plan = self._plan(event)
        parent = self.output.parent
        for mode, expected in (("missing", "inventory changed"),
                               ("changed", "evidence changed"),
                               ("extra", "inventory changed"),
                               ("symlink", "invalid consumer evidence file")):
            with self.subTest(mode=mode):
                self.output = parent / mode

                def damage(*args, **kwargs):
                    if mode == "missing":
                        (self.output / "consumer-plan.json").unlink()
                    elif mode == "changed":
                        (self.output / "setup.json").write_text("{}\n", encoding="utf-8")
                    elif mode == "extra":
                        (self.output / "unexpected.json").write_text("{}\n", encoding="utf-8")
                    else:
                        receipt = self.output / "checks/module/release/result.json"
                        receipt.unlink()
                        receipt.symlink_to(self.output / "policy.json")

                with patch.object(runner, "execute_python_tests", autospec=True,
                                  side_effect=damage) as run:
                    with self.assertRaisesRegex(ConfigError, expected):
                        self._run(plan, event)
                run.assert_called_once()
                self.assertFalse((self.output / "consumer-result.json").exists())

    def _permanent_event(self, name, branch, before):
        ref = f"refs/heads/{branch}"
        event = {"repository": {"id": REPOSITORY_ID},
                 "ref": ref if name == "push" else branch}
        if name == "push":
            event.update(before=before, after=self.head)
        return event, {"event_sha": self.head, "repository_id": REPOSITORY_ID,
                       "source_ref": ref}

    def _verify_completed(self, plan, event):
        return ci.verify_consumer_result(
            self.root, plan, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF, output=self.output)

    def _trusted_env(self, event, **variables):
        event_path = self.output.parent / "event.json"
        event_path.write_text(json.dumps(event), encoding="utf-8")
        pythonpath = os.pathsep.join(str((CONSUMER / "modules" / name / "src").resolve())
                                     for name in ("ci", "merge-policy"))
        return dict(os.environ, GITHUB_EVENT_PATH=str(event_path),
                    GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.policy_event_sha,
                    GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                    PYTHONPATH=pythonpath, PYTHONNOUSERSITE="1",
                    PYTHONDONTWRITEBYTECODE="1", **variables)

    def _trusted_cli(self, env, *args):
        return subprocess.run(
            [sys.executable, "-P", "-m", "cad_reference_ci.ci",
             "--root", str(self.root), *args],
            cwd=self.output.parent, env=env, text=True, capture_output=True)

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
        expected_files = {p.relative_to(self.output).as_posix(): p for p in self.output.rglob("*")
                          if p.is_file() and p.name != "consumer-result.json"}
        self.assertEqual(set(expected_files), set(result["evidence"]))
        for name, path in expected_files.items():
            raw = path.read_bytes()
            self.assertEqual({"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
                             result["evidence"][name])
        self.assertEqual(conclusion, result["conclusion"])
        observed = {"implementation": sys.implementation.name,
                    "python_version": platform.python_version(),
                    "cache_tag": sys.implementation.cache_tag,
                    "platform": sys.platform, "machine": platform.machine()}
        self.assertEqual(observed, plan["execution"]["runtime"])
        self.assertEqual(observed, result["runtime"])
        self.assertEqual(observed, self._read("setup.json")["runtime"])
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
        self.assertEqual(list(expected), [row["subject"] for row in result["checks"]])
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
