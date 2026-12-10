"""Check the unpublished candidate and configured reference identity."""
import os
import subprocess
import unittest
from pathlib import Path
import yaml


class ReferencePinTest(unittest.TestCase):
    def test_checkout_matches_pin(self):
        config = yaml.safe_load(Path("ci.yml").read_text(encoding="utf-8"))
        reference = config["dependencies"]["reference"]
        actual = subprocess.check_output(
            ["git", "-C", "reference", "rev-parse", "HEAD"], text=True
        ).strip()
        self.assertEqual(reference["revision"], actual)
        self.assertEqual(reference["revision"], os.environ["CANDIDATE_SHA"])
        self.assertEqual(reference["version"], os.environ["CANDIDATE_VERSION"])
        self.assertEqual(reference["status"], "unpublished-candidate")
