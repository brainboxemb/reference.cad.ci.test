"""Independent acceptance of the single integrated reference distribution."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
from time import perf_counter
import unittest
from zipfile import ZipFile

import cad_reference_ci
import cad_reference_release
from cad_reference_ci.items import discover_modules
from cad_reference_ci.module_checks import plan
from cad_reference_ci.roots import load_roots
from cad_reference_ci.runner import execute_python_tests
from cad_reference_release.snapshot import stamp, verify


class IntegratedSnapshotTests(unittest.TestCase):
    def test_exact_snapshot_and_all_copied_bytes(self):
        manifest = verify(Path("integrated-candidate.zip"),
                          version=os.environ["INTEGRATED_VERSION"],
                          source_sha=os.environ["INTEGRATED_SHA"])
        selected = json.loads(Path("reference/distribution/selection.json").read_text())
        self.assertEqual(set(selected), {r["path"] for r in manifest["files"]})
        self.assertGreaterEqual(len(selected), 1)
        for row in manifest["files"]:
            content = (Path("copied-reference") / row["path"]).read_bytes()
            self.assertEqual(row["sha256"], hashlib.sha256(content).hexdigest())
            if row["version_header"]:
                self.assertIn(b"Reference-Version: 0.0.0", content)
        self.assertEqual("0.0.0", manifest["version"])

    def test_copied_reference_discovers_all_five_modules(self):
        result = plan(Path("copied-reference"))
        self.assertTrue({"branch-cleanup", "ci", "merge-policy", "release", "run-evidence"}
                        <= {r["module"] for r in result["include"]})
        self.assertTrue(Path("copied-reference/.github/workflows/ci.yml").is_file())
        self.assertTrue(Path("copied-reference/.github/workflows/pages.yml").is_file())
        self.assertTrue(Path("copied-reference/.github/workflows/merge-policy.yml").is_file())

    def test_local_root_excluded_and_consumer_workflows_are_relocated(self):
        selection = json.loads(Path("reference/distribution/selection.json").read_text())
        self.assertFalse(Path("copied-reference/_local_root").exists())
        self.assertFalse(Path("copied-reference/workflows").exists())
        for name in ("ci.yml", "pages.yml", "merge-policy.yml"):
            target = ".github/workflows/" + name
            self.assertEqual("workflows/" + name, selection[target])
            source = (Path("reference") / selection[target]).read_bytes()
            expected, marked = stamp(target, source, os.environ["INTEGRATED_VERSION"])
            self.assertTrue(marked)
            self.assertEqual(expected, (Path("copied-reference") / target).read_bytes())
        self.assertIn(b"cad_reference_ci.module_checks",
                      Path("copied-reference/.github/workflows/ci.yml").read_bytes())
        self.assertNotIn(b"_local_root", Path("copied-reference/.github/workflows/ci.yml").read_bytes())
        self.assertIn(b"_local_root/modules/ci/src/ci.py",
                      Path("reference/.github/workflows/ci.yml").read_bytes())

    def test_complete_tracked_python_inventory(self):
        selected = json.loads(Path("reference/distribution/selection.json").read_text())
        tracked = subprocess.check_output(["git", "-C", "reference", "ls-files", "-z", "--", "modules"])
        paths = {p for p in tracked.decode("utf-8").split("\0")
                 if len(PurePosixPath(p).parts) >= 4
                 and PurePosixPath(p).parts[2] in ("src", "tests") and p.endswith(".py")}
        self.assertTrue(paths)
        for path in sorted(paths):
            with self.subTest(path=path):
                self.assertEqual(path, selected.get(path))
                self.assertTrue((Path("copied-reference") / path).is_file())

    def test_execute_exact_installed_modules(self):
        copied = Path("copied-reference").resolve()
        for package in (cad_reference_ci, cad_reference_release):
            self.assertTrue(Path(package.__file__).resolve().is_relative_to(copied))
        self.assertTrue(all(Path(p).resolve().is_relative_to(copied)
                            for p in os.environ["PYTHONPATH"].split(os.pathsep)))
        modules = discover_modules(copied, load_roots(copied))
        self.assertEqual({"branch-cleanup", "ci", "merge-policy", "release", "run-evidence"},
                         {module.id for module in modules})
        for module in modules:
            with self.subTest(module=module.id):
                started = perf_counter()
                execute_python_tests(module.root / "src", module.root / "tests", cwd=copied)
                print(f"Installed module {module.id}: {perf_counter() - started:.3f}s", flush=True)
