"""Independent expectations for the actual host-test matrix and its reasons."""
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

from cad_reference_ci.project_checks import resolve_plan


class HostPlanAcceptance(unittest.TestCase):
    def test_retained_plan_matches_actual_fixture(self):
        record = json.loads(Path("log-producer/host-plan.json").read_text())
        expected = {"include": [{"project": "lib"}, {"project": "tool"}],
                    "without_host_tests": ["cad", "minimal"]}
        self.assertEqual(expected, record["plan"])
        self.assertEqual("host-checks-only", record["scope"])
        self.assertEqual(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                         record["source_sha"])
        self.assertEqual(hashlib.sha256(json.dumps(expected, sort_keys=True,
            separators=(",", ":")).encode()).hexdigest(), record["plan_sha256"])
        decisions = {row["subject"]: (row["selected"], row["reason"])
                     for row in record["decisions"]}
        self.assertEqual({
            "project:cad": (True, "FULL_REQUESTED"),
            "project:cad:host-tests": (False, "HOST_TESTS_NOT_CONFIGURED"),
            "project:lib": (True, "FULL_REQUESTED"),
            "project:lib:host-tests": (True, "HOST_TESTS_SELECTED"),
            "project:minimal": (True, "FULL_REQUESTED"),
            "project:minimal:host-tests": (False, "HOST_TEST_TASK_NOT_SELECTED"),
            "project:tool": (True, "FULL_REQUESTED"),
            "project:tool:host-tests": (True, "HOST_TESTS_SELECTED"),
        }, decisions)
        effective = record["effective_configuration"]
        self.assertEqual("modules", effective["modules_root"])
        self.assertEqual("build", effective["build_root"])
        self.assertEqual(["cad", "lib", "minimal", "tool"], [p["id"] for p in effective["projects"]])
        self.assertGreaterEqual(record["elapsed_seconds"], 0)

    def test_focused_and_shared_reasons(self):
        result, record = resolve_plan(Path("."), ["fixtures/lib/root/src/fixture_library.py"])
        self.assertEqual({"include": [{"project": "lib"}], "without_host_tests": []}, result)
        self.assertEqual(["ROOT_UNCHANGED", "ROOT_CHANGED", "HOST_TESTS_SELECTED", "ROOT_UNCHANGED", "ROOT_UNCHANGED"],
                         [d["reason"] for d in record["decisions"]])
        result, record = resolve_plan(Path("."), ["ci.yml"])
        self.assertEqual(["cad", "minimal"], result["without_host_tests"])
        self.assertEqual(["lib", "tool"], [row["project"] for row in result["include"]])
        self.assertEqual(["SHARED_CHANGE"] * 4, [d["reason"] for d in record["decisions"]
                                               if d["subject"].count(":") == 1])
