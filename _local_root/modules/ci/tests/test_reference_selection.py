"""Independent branch selection checks."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("reference_target",
    Path(__file__).resolve().parents[1] / "tools/reference.py")
target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)


class ReferenceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.config = {"schema": 1, "reference": {"repository": target.REPOSITORY,
            "branch": "main", "candidate_version": "0.0.0"}}

    def test_default_and_explicit_branch(self):
        self.assertEqual("main", target.branch_target(self.config))
        for branch in ("dev", "exp", "issue/42-feature", "feature/test"):
            self.assertEqual(branch, target.branch_target(self.config, branch))

    def test_invalid_branch_rejected(self):
        for branch in ("refs/tags/v1", "HEAD", "a..b", "a\nb", "-x", "a~1", "a//b"):
            with self.subTest(branch=branch), self.assertRaises(ValueError):
                target.branch_target(self.config, branch)

    def test_other_repository_rejected(self):
        self.config["reference"]["repository"] = "elsewhere/reference"
        with self.assertRaises(ValueError):
            target.branch_target(self.config)
