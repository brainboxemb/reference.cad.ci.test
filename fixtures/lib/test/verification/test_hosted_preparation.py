"""Verify deterministic standalone trial preparation without GitHub writes."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from prepare import prepare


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

    def _git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.control), *args])
