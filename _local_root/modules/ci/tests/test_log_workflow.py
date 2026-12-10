"""Verify the completion workflow's restricted publication orchestration."""
from pathlib import Path
import re
import unittest

import yaml


class LogWorkflowTests(unittest.TestCase):
    def setUp(self):
        # BaseLoader retains the GitHub Actions 'on' key as a string.
        self.workflow = yaml.load(Path(".github/workflows/log.yml").read_text(),
                                  Loader=yaml.BaseLoader)

    def test_completion_trigger_excludes_recursion(self):
        self.assertEqual({"workflow_run": {"workflows": ["CI", "Scenario CI"], "types": ["completed"]}},
                         self.workflow["on"])
        self.assertNotEqual("CI", self.workflow["name"])

    def test_write_permission_isolated_to_trusted_completion_job(self):
        self.assertEqual({"actions": "read", "contents": "read"},
                         self.workflow["permissions"])
        jobs = self.workflow["jobs"]
        self.assertEqual({"collect"}, set(jobs))
        job = jobs["collect"]
        self.assertEqual({"actions": "read", "contents": "write"}, job["permissions"])
        self.assertNotIn("if", job)
        self.assertNotIn("concurrency", self.workflow)
        self.assertNotIn("concurrency", job)
        commands = [s["run"] for s in job["steps"] if "run" in s]
        self.assertEqual(1, len(commands))
        self.assertIn("python -m cad_reference_run_evidence.publish", commands[0])
        self.assertIn("--publish", commands[0])
        self.assertIn("--collect-job", commands[0])
        self.assertIn("--collect-artifact-reference", commands[0])
        self.assertEqual(2, commands[0].count("--archive-scope "))
        self.assertIn("--archive-scope .github/workflows/ci.yml=_local_root", commands[0])
        self.assertIn("--archive-scope .github/workflows/scenario.yml=fixtures/minimal", commands[0])
        self.assertNotIn("${{ inputs.", commands[0])
        uploads = [s for s in job["steps"] if "upload-artifact" in s.get("uses", "")]
        self.assertEqual(1, len(uploads))
        self.assertEqual("always()", uploads[0]["if"])

    def test_reviewed_reference_is_only_checkout(self):
        job = self.workflow["jobs"]["collect"]
        self.assertRegex(job["env"]["COLLECTOR_SHA"], r"^[0-9a-f]{40}$")
        self.assertEqual("${{ github.event.workflow_run.id }}".replace("\\", ""),
                         job["env"]["TARGET_RUN_ID"])
        self.assertEqual("${{ github.event.workflow_run.run_attempt }}".replace("\\", ""),
                         job["env"]["TARGET_ATTEMPT"])
        checkouts = [s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(1, len(checkouts))
        self.assertEqual("brainboxemb/reference.cad.ci", checkouts[0]["with"]["repository"])
        self.assertEqual("${{ env.COLLECTOR_SHA }}".replace("\\", ""), checkouts[0]["with"]["ref"])
        self.assertEqual("false", checkouts[0]["with"]["persist-credentials"])
        self.assertFalse(any("download-artifact" in s.get("uses", "") for s in job["steps"]))
