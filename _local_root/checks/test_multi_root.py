"""Independent acceptance of the shared root planner on actual fixture roots."""
from pathlib import Path
import hashlib
import json
from zipfile import ZipFile
import unittest

from cad_reference_ci.roots import load_roots


class MultiRootAcceptance(unittest.TestCase):
    def setUp(self):
        self.roots = load_roots(Path("."))

    def test_project_identity(self):
        self.assertEqual(
            [("cad", "roots/cad", "catalog"), ("lib", "roots/lib", "library"), ("minimal", "roots/minimal", "library"), ("tool", "roots/tool", "tool")],
            [(p.id, str(p.path), p.profile) for p in self.roots.projects])

    def test_actual_fixture_changes(self):
        for name, path in (("lib", "roots/lib/src/fixture_library.py"),
                           ("cad", "roots/cad/models/box/cbpf/model.py"),
                           ("tool", "roots/tool/src/fixture_tool.py")):
            with self.subTest(project=name):
                self.assertEqual([name], [p.id for p in self.roots.affected([path])])

    def test_shared_change_and_multiple_roots(self):
        self.assertEqual(self.roots.projects, self.roots.affected(["ci.yml"]))
        self.assertEqual(["cad", "tool"], [p.id for p in self.roots.affected(
            ["roots/cad/build.yml", "roots/tool/ci.yml"])])

    def test_distinct_outputs(self):
        for scope in ("main", "test", "dev", "exp"):
            for name in ("cad", "lib", "minimal", "tool"):
                self.assertEqual(f"build/{scope}/{name}",
                                 str(self.roots.output_path(scope, name)))

    def test_planner_is_the_installed_snapshot(self):
        import cad_reference_ci.roots as planner
        self.assertTrue(Path(planner.__file__).resolve().is_relative_to(
            Path("modules/ci/src").resolve()))
        selection = json.loads(Path("_local_root/ci-selection.json").read_text())
        record = json.loads(Path(".reference/installed.json").read_text())
        self.assertEqual(selection, sorted(row["path"] for row in record["files"]))
        with ZipFile("ci-candidate.zip") as archive:
            for row in record["files"]:
                data = Path(row["path"]).read_bytes()
                self.assertEqual(archive.read(row["path"]), data)
                self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest())

    def test_actual_catalog_model_fixture_metadata(self):
        import yaml
        root = Path("roots/cad/models/box")
        config = yaml.safe_load((root / "ci.yml").read_text())
        self.assertEqual("forge", config["builder"])
        self.assertTrue((root / config["source"]).is_file())
        expected = yaml.safe_load((root / "verify/model.expected.yml").read_text())
        self.assertEqual([20, 15, 10], expected["bodies"][0]["maximum"])
        self.assertEqual(40 * 30 * 10, expected["bodies"][0]["volume_mm3"])
