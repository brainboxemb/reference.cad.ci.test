"""The reference checkout must match the candidate configuration."""
import subprocess
import unittest
from pathlib import Path
import yaml


class ReferencePinTest(unittest.TestCase):
    def test_checkout_matches_pin(self):
        config = yaml.safe_load(Path("ci.yml").read_text(encoding="utf-8"))
        actual = subprocess.check_output(["git", "-C", "reference", "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(config["dependencies"]["reference"]["revision"], actual)
