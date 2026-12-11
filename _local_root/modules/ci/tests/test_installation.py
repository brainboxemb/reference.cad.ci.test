"""Independent acceptance of the exact snapshot and local copies."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
from zipfile import ZipFile

from cad_reference_release.install import install


class SnapshotInstallationTests(unittest.TestCase):
    def setUp(self):
        self.archive = Path(os.environ["SNAPSHOT"])
        self.version = os.environ["CANDIDATE_VERSION"]
        self.sha = os.environ["CANDIDATE_SHA"]
        self.paths = json.loads(Path("_local_root/modules/ci/data/selection.json").read_text())
        self.state = json.loads(Path(".reference/installed.json").read_text())

    def test_exact_snapshot_identity_and_local_bytes(self):
        with ZipFile(self.archive) as snapshot:
            manifest = json.loads(snapshot.read("reference-manifest.json"))
            self.assertEqual(self.version, manifest["version"])
            self.assertEqual(self.sha, manifest["source_sha"])
            self.assertEqual(set(self.paths) | {"reference-manifest.json"},
                             set(snapshot.namelist()))
            self.assertEqual(self.paths, sorted(row["path"] for row in manifest["files"]))
            self.assertEqual(manifest["files"], self.state["files"])
            self.assertEqual(self.version, self.state["version"])
            self.assertEqual(self.sha, self.state["source_sha"])
            for row in manifest["files"]:
                with self.subTest(path=row["path"]):
                    data = Path(row["path"]).read_bytes()
                    self.assertEqual(snapshot.read(row["path"]), data)
                    self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest())
                    if row["version_header"]:
                        self.assertIn(f"Reference-Version: {self.version}".encode(), data)

    def test_no_local_tracked_files_changed(self):
        self.assertEqual("", subprocess.check_output(
            ["git", "diff", "--name-only", "HEAD"], text=True
        ).strip())

    def test_repeat_install_is_noop(self):
        self.assertEqual((), install(self.archive, Path("."), self.version,
                                    self.paths, source_sha=self.sha))

    def test_modules_are_local_copies(self):
        import cad_reference_release.install as installer
        self.assertTrue(Path(installer.__file__).resolve().is_relative_to(
            Path("modules/release/src").resolve()))
