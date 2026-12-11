"""Verify deterministic standalone trial preparation without GitHub writes."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from prepare import prepare
from verify import _expected_fixture


_FIXTURE = Path(__file__).resolve().parents[2]
_PRODUCT = ("README.md", "ci.yml", "build.yml", "src/fixture_library.py",
            "tests/test_library.py")
_HOSTED = ("ci.yml", "modules.md", "verify.py")
_REFERENCE = "1" * 40


class HostedPreparationAcceptance(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.control = self.directory / "control"
        self.control.mkdir()
        self._git("init", "-q")
        self._git("config", "user.name", "Fixture")
        self._git("config", "user.email", "fixture@example.invalid")
        for group, names in (("root", _PRODUCT), ("test/hosted", _HOSTED)):
            for name in names:
                path = self.control / "fixtures/lib" / group / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((_FIXTURE / group / name).read_bytes())
        self._git("add", ".")
        self._git("commit", "-qm", "Controlled trial inputs")
        self.revision = self._git("rev-parse", "HEAD").decode().strip()

    def test_exact_standalone_tree_and_explicit_pins_without_ref_changes(self):
        before = self._git("show-ref")
        output = self.directory / "trial"
        record = prepare(self.control, _REFERENCE, output)
        expected = {name: (_FIXTURE / "root" / name).read_bytes() for name in _PRODUCT}
        expected["modules/README.md"] = (_FIXTURE / "test/hosted/modules.md").read_bytes()
        workflow = (_FIXTURE / "test/hosted/ci.yml").read_text(encoding="utf-8")
        lines = workflow.splitlines(keepends=True)
        expected[".github/workflows/ci.yml"] = "".join(
            f"      REFERENCE_SHA: {_REFERENCE}\n" if line.startswith("      REFERENCE_SHA: ")
            else f"      VERIFICATION_SHA: {self.revision}\n" if line.startswith("      VERIFICATION_SHA: ")
            else line for line in lines).encode("utf-8")
        actual = {path.relative_to(output).as_posix(): path.read_bytes()
                  for path in output.rglob("*") if path.is_file()}
        self.assertEqual(expected, actual)
        self.assertEqual({"reference_sha": _REFERENCE, "verification_sha": self.revision,
                          "files": {name: hashlib.sha256(data).hexdigest()
                                    for name, data in expected.items()}}, record)
        self.assertEqual(record, prepare(self.control, _REFERENCE, self.directory / "repeat"))
        self.assertEqual(before, self._git("show-ref"))
        self.assertEqual(b"", self._git("status", "--porcelain=v1"))

    def test_dirty_inputs_and_unsafe_output_reject_before_creating_tree(self):
        output = self.directory / "trial"
        for path, ref in ((self.control / "inside", _REFERENCE),
                          (output, "main"), (self.control, _REFERENCE)):
            with self.subTest(path=path, ref=ref), self.assertRaises(ValueError):
                prepare(self.control, ref, path)
        self.assertFalse(output.exists())
        self.assertFalse((self.control / "inside").exists())
        changed = self.control / "fixtures/lib/root/src/fixture_library.py"
        changed.write_text("# dirty", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clean"):
            prepare(self.control, _REFERENCE, output)
        self.assertFalse(output.exists())
        self._git("checkout", "--", str(changed.relative_to(self.control)))
        extra = self.control / "fixtures/lib/root/untracked.txt"
        extra.write_text("extra", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clean"):
            prepare(self.control, _REFERENCE, output)
        self.assertFalse(output.exists())

    def test_actual_control_checkout_preparation(self):
        control = _FIXTURE.parents[1]
        reference = os.environ["HOSTED_TRIAL_REFERENCE_SHA"]
        output = self.directory / "actual-control"
        command = [sys.executable, str(_FIXTURE / "test/hosted/prepare.py"),
                   "--reference-sha", reference, "--output", str(output)]
        record = json.loads(subprocess.check_output(command, cwd=control, text=True))
        self.assertEqual(os.environ["EXPECTED_SOURCE_SHA"], record["verification_sha"])
        self.assertEqual(reference, record["reference_sha"])
        # Git object IDs allow direct comparison with a subsequent actual EXP tree.
        blobs = {}
        for path in sorted(output.rglob("*")):
            if path.is_file():
                data = path.read_bytes()
                name = path.relative_to(output).as_posix()
                self.assertEqual(hashlib.sha256(data).hexdigest(), record["files"][name])
                header = f"blob {len(data)}".encode("ascii") + b"\0"
                blobs[name] = hashlib.sha1(header + data).hexdigest()
        self.assertEqual(set(record["files"]), set(blobs))
        self.assertEqual(set(_PRODUCT) | {"modules/README.md", ".github/workflows/ci.yml"},
                         set(blobs))
        print("Prepared EXP blobs: " + json.dumps(blobs, sort_keys=True), flush=True)

    def test_independent_hosted_inventory_rejects_unexpected_or_altered_inputs(self):
        output = self.directory / "trial"
        prepare(self.control, _REFERENCE, output)
        def git(*args):
            return subprocess.check_output(["git", "-C", str(output), *args])
        git("init", "-q")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("add", ".")
        git("commit", "-qm", "Prepared trial")
        fixture = self.control / "fixtures/lib"
        self.assertEqual("success", _expected_fixture(
            output, fixture, _REFERENCE, self.revision))
        source = output / "src/fixture_library.py"
        baseline = source.read_bytes()
        source.write_bytes(baseline.replace(b"return width * height", b"return width + height"))
        self.assertEqual("failure", _expected_fixture(
            output, fixture, _REFERENCE, self.revision))
        source.write_bytes(baseline)
        workflow = output / ".github/workflows/ci.yml"
        original = workflow.read_bytes()
        workflow.write_bytes(original + b"\n# altered")
        with self.assertRaises(RuntimeError):
            _expected_fixture(output, fixture, _REFERENCE, self.revision)
        workflow.write_bytes(original)
        (output / "extra.txt").write_text("extra", encoding="utf-8")
        git("add", "extra.txt")
        git("commit", "-qm", "Unexpected file")
        with self.assertRaisesRegex(RuntimeError, "inventory"):
            _expected_fixture(output, fixture, _REFERENCE, self.revision)

    def _git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.control), *args])
