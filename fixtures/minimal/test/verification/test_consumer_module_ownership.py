"""Verify direct module ownership against existing CBPF Remote declarations."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import items, runner
from cad_reference_ci.ci import plan_changes
from cad_reference_ci.roots import ConfigError, load_roots

from consumer_fixture import CONSUMER


_DATA = json.loads((Path(__file__).parent / "data/cbpf_remote_modules.json").read_text(
    encoding="utf-8"))


class ConsumerModuleOwnership(unittest.TestCase):
    def setUp(self):
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "ci.yml").write_text(
            "schema: 1\nroots:\n  modules: modules\n  output: build\n", encoding="utf-8")
        for name, metadata in _DATA["modules"].items():
            module = self.root / "modules" / name
            (module / "src").mkdir(parents=True)
            (module / "tests").mkdir()
            (module / "ci.yml").write_text(metadata, encoding="utf-8")
            (module / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        self.modules = items.discover_modules(self.root, load_roots(self.root))

    def test_existing_remote_direct_watch_matches(self):
        self.assertTrue(Path(items.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        self.assertEqual(["build", "ci", "verification"], [m.id for m in self.modules])
        cases = {
            "modules/build/tests/test_build.py": ["build"],
            "containers/build/Dockerfile": ["build"],
            ".github/workflows/build-environment.yml": ["build"],
            "ci.yml": ["ci"],
            "build.yml": ["ci"],
            "Cargo.lock": ["ci"],
            ".cargo/config.toml": ["ci"],
            "src/gui/editor/widget.rs": ["verification"],
            "crates/control/tests/transport.rs": ["verification"],
            ".gitmodules": ["verification"],
            "vendor/cbpf": ["verification"],
            "vendor/cbpf/README.md": ["verification"],
            "docs/README.md": [],
            "README.md": [],
            "unknown.rs": [],
            "Cargo.LOCK": [],
        }
        for path, expected in cases.items():
            with self.subTest(path=path):
                direct = items.matching_modules(self.modules, path)
                self.assertIsInstance(direct, tuple)
                self.assertEqual(expected, [m.id for m in direct])
        self.assertEqual("full", items.matching_modules(self.modules, "Cargo.lock")[0].impact)

    def test_direct_and_expanded_selection_remain_distinct(self):
        for path, expected, reason in (
                ("Cargo.lock", ["build", "ci", "verification"], "FULL_IMPACT"),
                ("unknown.rs", ["build", "ci", "verification"], "UNOWNED_CHANGE"),
                ("src/lib.rs", ["verification"], "WATCH_MATCH")):
            with self.subTest(path=path):
                selected, reasons = items.select_affected(self.modules, [path])
                self.assertEqual(expected, [m.id for m in selected])
                self.assertTrue(all(reasons[name] == reason for name in expected))
        first = replace(self.modules[0], watch=self.modules[0].watch + ("src/**",))
        inventory = (first, *self.modules[1:])
        self.assertEqual((first, self.modules[2]), items.matching_modules(inventory, "src/lib.rs"))
        self.assertEqual((self.modules[2], first),
                         items.matching_modules(tuple(reversed(inventory)), "src/lib.rs"))
        for path in ("", "../outside", "/absolute", "src//lib.rs", None):
            with self.subTest(path=path), self.assertRaises(ConfigError):
                items.matching_modules(self.modules, path)

    def test_real_rename_preserves_both_owner_matches(self):
        self.git("init", "--initial-branch=main")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Independent fixture")
        (self.root / "src").mkdir()
        (self.root / "src/old.rs").write_text("fn example() {}\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-m", "Initial fixture")
        before = self.git("rev-parse", "HEAD")
        (self.root / "containers/build").mkdir(parents=True)
        self.git("mv", "src/old.rs", "containers/build/old.rs")
        self.git("commit", "-m", "Move file between owners")
        after = self.git("rev-parse", "HEAD")
        evidence = plan_changes(self.root, "push",
                                {"before": before, "after": after, "ref": "refs/heads/main",
                                 "repository": {"id": 101}},
                                event_sha=after, repository_id=101,
                                source_ref="refs/heads/main")
        self.assertEqual(["containers/build/old.rs", "src/old.rs"], evidence["changed_paths"])
        self.assertEqual([["build"], ["verification"]],
                         [[m.id for m in items.matching_modules(self.modules, path)]
                          for path in evidence["changed_paths"]])

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       text=True, stderr=subprocess.STDOUT).strip()
