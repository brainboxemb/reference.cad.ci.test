"""Verify the installed dependency helper using existing consumer declarations."""

from pathlib import Path
import unittest

from cad_reference_ci import dependencies

from consumer_fixture import CONSUMER


class ConsumerDependencyAcceptance(unittest.TestCase):
    def test_runtime_action_prerequisites(self):
        # Subgraph of lib.rs.cad.forge.runtime at
        # c946e3f15310a7d1890a2e8d719293e4ef9d8659, ci.yml actions.needs.
        graph = {
            "validate": [],
            "python-style": ["validate"],
            "dependencies": ["validate"],
            "unit": ["dependencies"],
            "prepare-forge": ["validate"],
            "references": ["prepare-forge"],
            "runtime": ["unit", "references"],
            "wasm-forge-build": ["references"],
            "wasmtime-build": ["wasm-forge-build"],
            "release-inventory": ["validate"],
        }
        self.assertTrue(Path(dependencies.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        self.assertEqual(("validate", "dependencies", "unit", "prepare-forge",
                          "references", "runtime", "wasm-forge-build", "wasmtime-build"),
                         dependencies.prerequisite_order(graph, ["wasmtime-build", "runtime"]))
        self.assertEqual(("references", "runtime", "wasm-forge-build", "wasmtime-build"),
                         dependencies.dependent_order(graph, ["references"]))

    def test_catalog_export_impact_is_not_execution_dependency(self):
        # Subgraph of 2026-011-04.cad.cbpf.catalog at
        # 7609a6c68aad20da94857cc529a4ff5b0c760f2f, model-local ci.yml files.
        exported = {
            "mounting-rail-m8": [],
            "mft-rail-corner-bracket": ["mounting-rail-m8"],
            "mft-rail-corner-insert": [],
            "mft-rail-corner-assembly": ["mounting-rail-m8", "mft-rail-corner-bracket",
                                         "mft-rail-corner-insert"],
            "simple-mft": [],
            "guide-rail": [],
            "flex-bench-dog": [],
            "simple-mft-assembly": ["simple-mft", "guide-rail", "mounting-rail-m8",
                                    "flex-bench-dog", "mft-rail-corner-bracket",
                                    "mft-rail-corner-insert"],
        }
        self.assertEqual(("mounting-rail-m8", "mft-rail-corner-bracket",
                          "mft-rail-corner-assembly", "simple-mft-assembly"),
                         dependencies.dependent_order(exported, ["mounting-rail-m8"]))
        self.assertEqual(("mft-rail-corner-insert", "mft-rail-corner-assembly",
                          "simple-mft-assembly"),
                         dependencies.dependent_order(exported, ["mft-rail-corner-insert"]))
        # The catalog explicitly declares execution_dependencies: [] for the two
        # assemblies because their components are imported within the assembly.
        execution = {name: list(required) for name, required in exported.items()}
        for name in ("mft-rail-corner-assembly", "simple-mft-assembly"):
            execution[name] = []
        self.assertEqual(("mft-rail-corner-assembly",),
                         dependencies.prerequisite_order(execution, ["mft-rail-corner-assembly"]))
        self.assertEqual(("simple-mft-assembly",),
                         dependencies.prerequisite_order(execution, ["simple-mft-assembly"]))
