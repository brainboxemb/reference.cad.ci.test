"""Independently verify exact durable policy review, not policy authorization."""

import copy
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

from consumer_fixture import ConsumerFixture, MODULES, PR_REF, REPOSITORY_ID


class ConsumerPolicyReviewAcceptance(ConsumerFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)

    def test_unchanged_review_has_exact_declared_inventory(self):
        event = self._pr()
        plan = self._plan(event)
        report = self._review(plan, event)
        paths = self._durable_paths()
        self.assertEqual(self._expected(plan, event, paths, paths), report)
        self.assertTrue(report["unchanged"])
        receipt = self._verify(plan, event)
        self.assertEqual(sorted(paths), receipt["verified_paths"])
        self.assertEqual("", self._git("status", "--porcelain"))

    def test_review_excludes_build_request_and_reports_all_changed_policy(self):
        request = "fixtures/tool/root/build.yml"
        plan, event = self._policy_candidate({
            request: "schema: 1\nbranch: issue/work\ntasks: [build]\n",
        })
        report = self._review(plan, event)
        self.assertTrue(report["unchanged"])
        self.assertNotIn(request, {row["path"] for row in report["paths"]})

        self._git("checkout", "--detach", self.head)
        project = "fixtures/tool/root/ci.yml"
        module = "modules/release/pyproject.toml"
        plan, event = self._policy_candidate({
            project: (self.root / project).read_text().replace("host_tests: true", "host_tests: false"),
            module: (self.root / module).read_text() + "\n# reviewed dependency change\n",
        })
        report = self._review(plan, event)
        paths = self._durable_paths()
        self.assertEqual(self._expected(plan, event, paths, paths), report)
        self.assertEqual({project, module}, self._changed(report))
        self.assertFalse(report["unchanged"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._verify(plan, event)

    def test_removed_declared_project_remains_visible_with_files_still_present(self):
        config = (self.root / "ci.yml").read_text()
        plan, event = self._policy_candidate({
            "ci.yml": config.replace("    tool: fixtures/tool/root\n", ""),
        })
        path = "fixtures/tool/root/ci.yml"
        self.assertTrue((self.root / path).is_file())
        paths = self._durable_paths()
        report = self._review(plan, event)
        self.assertEqual(self._expected(plan, event, paths, paths - {path}), report)
        removed = next(row for row in report["paths"] if row["path"] == path)
        self.assertEqual("removed", removed["status"])
        self.assertIsNone(removed["candidate"])

    def test_relocated_module_root_preserves_both_declared_inventories(self):
        config = (self.root / "ci.yml").read_text()
        self.assertIn("modules: modules", config)
        updates = {"ci.yml": config.replace("modules: modules", "modules: alternate-modules")}
        module_paths = {f"modules/{name}/{file}" for name in MODULES
                        for file in ("ci.yml", "pyproject.toml")}
        for path in module_paths:
            updates[path.replace("modules/", "alternate-modules/", 1)] = (
                self.root / path).read_text()
        plan, event = self._policy_candidate(updates)
        paths = self._durable_paths()
        new_paths = (paths - module_paths) | {
            path.replace("modules/", "alternate-modules/", 1) for path in module_paths}
        report = self._review(plan, event)
        self.assertEqual(self._expected(plan, event, paths, new_paths), report)
        self.assertEqual(10, sum(row["status"] == "removed" for row in report["paths"]))
        self.assertEqual(10, sum(row["status"] == "added" for row in report["paths"]))
        self.assertTrue((self.root / "modules/ci/ci.yml").is_file())
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change:"):
            self._verify(plan, event)

    def test_added_and_removed_module_metadata_reported_in_full(self):
        plan, event = self._policy_candidate({
            "modules/extra/ci.yml": "schema: 1\nid: extra\nkind: python\n",
            "modules/extra/pyproject.toml": '[project]\nname = "extra"\nversion = "1.0"\n',
        }, remove=("modules/release",))
        paths = self._durable_paths()
        expected = paths - {"modules/release/ci.yml", "modules/release/pyproject.toml"}
        expected |= {"modules/extra/ci.yml", "modules/extra/pyproject.toml"}
        report = self._review(plan, event)
        self.assertEqual(self._expected(plan, event, paths, expected), report)
        self.assertEqual(2, sum(row["status"] == "added" for row in report["paths"]))
        self.assertEqual(2, sum(row["status"] == "removed" for row in report["paths"]))

    def test_exact_target_mode_change_is_reported_without_blob_change(self):
        path = "modules/release/ci.yml"
        self._git("checkout", "--detach", self.base)
        (self.root / path).chmod(0o755)
        self._git("update-index", "--chmod=+x", path)
        self._git("commit", "-m", "target mode change")
        target = self._git("rev-parse", "HEAD")
        self.assertEqual("", self._git("status", "--porcelain"))
        self._git("checkout", "--detach", self.head)
        event = self._pr()
        event["pull_request"]["base"]["sha"] = target
        plan = self._plan(event)
        report = self._review(plan, event)
        row = next(row for row in report["paths"] if row["path"] == path)
        self.assertEqual("modified", row["status"])
        self.assertEqual(row["target"]["blob_sha"], row["candidate"]["blob_sha"])
        self.assertEqual(("100755", "100644"), (row["target"]["mode"], row["candidate"]["mode"]))
        self.assertEqual(target, report["target_sha"])
        self.assertEqual(self.base, plan["source"]["comparison_base"])

    def test_missing_or_invalid_target_metadata_rejects_review(self):
        for path, replacement, expected in (
                ("ci.yml", "schema: 9\nroots: {}\n", "invalid schema"),
                ("fixtures/tool/root/ci.yml", None, "invalid durable policy inventory"),
                ("modules/release/pyproject.toml", None, "invalid durable policy inventory")):
            with self.subTest(path=path):
                self._git("checkout", "--detach", self.base)
                if replacement is None:
                    self._git("rm", path)
                else:
                    (self.root / path).write_text(replacement)
                target = self._commit("invalid target policy")
                self._git("checkout", "--detach", self.head)
                event = self._pr()
                event["pull_request"]["base"]["sha"] = target
                plan = self._plan(event)
                with self.assertRaisesRegex(ConfigError, expected):
                    self._review(plan, event)

    def test_review_cli_is_read_only_and_cannot_authorize_execution(self):
        config = (self.root / "ci.yml").read_text()
        plan, event = self._policy_candidate({"ci.yml": config + "\n# proposed policy\n"})
        report = self._review(plan, event)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            request, event_path = directory / "plan.json", directory / "event.json"
            request.write_text(json.dumps(plan), encoding="utf-8")
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = dict(os.environ, GITHUB_EVENT_PATH=str(event_path),
                       GITHUB_EVENT_NAME="pull_request", GITHUB_SHA=self.policy_event_sha,
                       GITHUB_REPOSITORY_ID=str(REPOSITORY_ID), GITHUB_REF=PR_REF,
                       PYTHONDONTWRITEBYTECODE="1")
            command = [sys.executable, "-m", "cad_reference_ci.ci",
                       "--root", str(self.root), "--review-consumer-policy",
                       "--request", str(request)]
            result = subprocess.run(command, env=env, text=True, capture_output=True, check=True)
            self.assertEqual(report, json.loads(result.stdout))
            invalid = subprocess.run(command + ["--output", str(directory / "output")],
                                     env=env, text=True, capture_output=True)
            self.assertNotEqual(0, invalid.returncode)
            self.assertEqual({request, event_path}, set(directory.iterdir()))
            altered = copy.deepcopy(plan)
            altered["scope"] = "affected"
            request.write_text(json.dumps(altered), encoding="utf-8")
            invalid = subprocess.run(command, env=env, text=True, capture_output=True)
            self.assertNotEqual(0, invalid.returncode)
            self.assertEqual("", invalid.stdout)
        self.assertFalse(report["unchanged"])
        with self.assertRaisesRegex(ConfigError, "unapproved durable policy change"):
            self._verify(plan, event)

    def _review(self, plan, event):
        return ci.review_consumer_policy(
            self.root, plan, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _verify(self, plan, event):
        return ci.verify_consumer_policy(
            self.root, plan, "pull_request", event, event_sha=self.policy_event_sha,
            repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _durable_paths(self):
        paths = {"ci.yml"}
        paths.update(f"fixtures/{name}/root/ci.yml"
                     for name in ("cad", "lib", "minimal", "tool"))
        paths.update(f"modules/{name}/{file}" for name in MODULES
                     for file in ("ci.yml", "pyproject.toml"))
        return paths

    def _expected(self, plan, event, target_paths, candidate_paths):
        source = plan["source"]
        target = event["pull_request"]["base"]["sha"]
        rows = []
        for path in sorted(target_paths | candidate_paths):
            old = self._blob(target, path) if path in target_paths else None
            new = self._blob(source["checkout_sha"], path) if path in candidate_paths else None
            status = ("added" if old is None else "removed" if new is None else
                      "unchanged" if old == new else "modified")
            rows.append({"path": path, "target": old, "candidate": new, "status": status})
        return {"schema": 1, "kind": "consumer-policy-review",
                "repository_id": REPOSITORY_ID, "event_ref": PR_REF,
                "source_sha": event["pull_request"]["head"]["sha"],
                "checkout_sha": self._git("rev-parse", "HEAD"), "target_sha": target,
                "plan_sha256": plan["plan_sha256"],
                "unchanged": all(row["status"] == "unchanged" for row in rows),
                "paths": rows}

    def _blob(self, sha, path):
        header, name = self._git("ls-tree", sha, "--", path).split("\t", 1)
        mode, kind, oid = header.split()
        self.assertEqual(path, name)
        self.assertEqual("blob", kind)
        return {"mode": mode, "blob_sha": oid}

    def _changed(self, report):
        return {row["path"] for row in report["paths"] if row["status"] != "unchanged"}
