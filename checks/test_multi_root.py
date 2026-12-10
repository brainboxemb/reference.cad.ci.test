"""Independent acceptance of the shared root planner on actual fixture roots."""
from pathlib import Path
import unittest

from cad_reference_ci.roots import load_roots


class MultiRootAcceptance(unittest.TestCase):
    def setUp(self):
        self.roots = load_roots(Path("."))

    def test_project_identity(self):
        self.assertEqual(
            [("cad", "cad", "catalog"), ("lib", "lib", "library"), ("tool", "tool", "tool")],
            [(p.id, str(p.path), p.profile) for p in self.roots.projects])

    def test_actual_fixture_changes(self):
        for name, path in (("lib", "lib/src/fixture_library.py"),
                           ("cad", "cad/models/box/model.json"),
                           ("tool", "tool/src/fixture_tool.py")):
            with self.subTest(project=name):
                self.assertEqual([name], [p.id for p in self.roots.affected([path])])

    def test_shared_change_and_multiple_roots(self):
        self.assertEqual(self.roots.projects, self.roots.affected(["ci.yml"]))
        self.assertEqual(["cad", "tool"], [p.id for p in self.roots.affected(
            ["cad/build.yml", "tool/ci.yml"])])

    def test_distinct_outputs(self):
        for scope in ("main", "test", "dev", "exp"):
            for name in ("cad", "lib", "tool"):
                self.assertEqual(f"build/{scope}/{name}",
                                 str(self.roots.output_path(scope, name)))
