"""Independent acceptance of the single integrated reference distribution."""
import hashlib
import json
import os
from pathlib import Path
import unittest
from zipfile import ZipFile

from cad_reference_ci.module_checks import plan
from cad_reference_release.snapshot import stamp, verify


class IntegratedSnapshotTests(unittest.TestCase):
    def test_exact_snapshot_and_all_copied_bytes(self):
        manifest = verify(Path("integrated-candidate.zip"),
                          version=os.environ["INTEGRATED_VERSION"],
                          source_sha=os.environ["INTEGRATED_SHA"])
        selected = json.loads(Path("integrated/distribution/selection.json").read_text())
        self.assertEqual(set(selected), {r["path"] for r in manifest["files"]})
        self.assertEqual(88, len(selected))
        for row in manifest["files"]:
            content = (Path("copied-reference") / row["path"]).read_bytes()
            self.assertEqual(row["sha256"], hashlib.sha256(content).hexdigest())
            if row["version_header"]:
                self.assertIn(b"Reference-Version: 0.0.0", content)
        self.assertEqual("0.0.0", manifest["version"])

    def test_copied_reference_discovers_all_five_modules(self):
        result = plan(Path("copied-reference"))
        self.assertEqual({"branch-cleanup", "ci", "merge-policy", "release", "run-evidence"},
                         {r["module"] for r in result["include"]})
        self.assertEqual(5, len(result["include"]))
        self.assertTrue(Path("copied-reference/.github/workflows/ci.yml").is_file())
        self.assertTrue(Path("copied-reference/.github/workflows/pages.yml").is_file())
        self.assertTrue(Path("copied-reference/.github/workflows/merge-policy.yml").is_file())

    def test_local_root_excluded_and_consumer_workflows_are_relocated(self):
        selection = json.loads(Path("integrated/distribution/selection.json").read_text())
        self.assertFalse(Path("copied-reference/_local_root").exists())
        self.assertFalse(Path("copied-reference/workflows").exists())
        for name in ("ci.yml", "pages.yml", "merge-policy.yml"):
            target = ".github/workflows/" + name
            self.assertEqual("workflows/" + name, selection[target])
            source = (Path("integrated") / selection[target]).read_bytes()
            expected, marked = stamp(target, source, os.environ["INTEGRATED_VERSION"])
            self.assertTrue(marked)
            self.assertEqual(expected, (Path("copied-reference") / target).read_bytes())
        self.assertIn(b"cad_reference_ci.module_checks",
                      Path("copied-reference/.github/workflows/ci.yml").read_bytes())
        self.assertNotIn(b"_local_root", Path("copied-reference/.github/workflows/ci.yml").read_bytes())
        self.assertIn(b"_local_root/tools/ci.py",
                      Path("integrated/.github/workflows/ci.yml").read_bytes())
