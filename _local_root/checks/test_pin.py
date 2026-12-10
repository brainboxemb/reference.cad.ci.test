"""Verify every acceptance job uses the run's resolved reference revision."""
import os
import subprocess
import unittest
from pathlib import Path
import yaml


class ReferencePinTest(unittest.TestCase):
    def test_checkout_matches_pin(self):
        config = yaml.safe_load(Path("_local_root/ci.yml").read_text())
        reference = config["reference"]
        actual = subprocess.check_output(
            ["git", "-C", "reference", "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(os.environ["CANDIDATE_SHA"], actual)
        self.assertEqual(reference["candidate_version"], os.environ["CANDIDATE_VERSION"])
        self.assertTrue(os.environ["REFERENCE_BRANCH"])
