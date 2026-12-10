"""Independently verify the catalog fixture metadata, not engine execution."""
from pathlib import Path
import unittest


class CatalogFixtureAcceptance(unittest.TestCase):
    def test_actual_catalog_model_fixture_metadata(self):
        import yaml
        root = Path("fixtures/cad/root/models/box")
        config = yaml.safe_load((root / "ci.yml").read_text())
        self.assertEqual("forge", config["builder"])
        self.assertTrue((root / config["source"]).is_file())
        expected = yaml.safe_load((root / "verify/model.expected.yml").read_text())
        self.assertEqual([20, 15, 10], expected["bodies"][0]["maximum"])
        self.assertEqual(40 * 30 * 10, expected["bodies"][0]["volume_mm3"])
