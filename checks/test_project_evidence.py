"""Check actual host evidence from a dynamically selected project job."""
import json
import os
from pathlib import Path
import subprocess
import unittest


class ProjectEvidence(unittest.TestCase):
    def test_exact_project_and_scope(self):
        project = os.environ["PROJECT_ID"]
        evidence = json.loads(Path(f"build/test/{project}/host-tests.json").read_text())
        self.assertEqual("passed", evidence["status"])
        self.assertEqual(project, evidence["project"])
        self.assertEqual("test", evidence["scope"])
        self.assertEqual("host-tests", evidence["check"])
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(sha, evidence["source_sha"])
        self.assertEqual(os.environ["EXPECTED_SOURCE_SHA"], sha)
        self.assertEqual([project], sorted(p.name for p in Path("build/test").iterdir()))
        self.assertFalse(Path("build/dev").exists())
