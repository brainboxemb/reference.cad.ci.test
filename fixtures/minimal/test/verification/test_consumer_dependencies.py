"""Verify the installed dependency helper using existing consumer declarations."""

from pathlib import Path
import unittest
from unittest.mock import patch

from cad_reference_ci import dependencies, runner
from cad_reference_ci.roots import ConfigError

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


    def test_catalog_local_verification_and_exported_impact_remain_distinct(self):
        # Same inventory and dependency/enablement semantics as the catalog's
        # test_selection.py at 7609a6c68aad20da94857cc529a4ff5b0c760f2f.
        graph = {
            "box": [],
            "plate": [],
            "screen": ["box"],
            "case": ["screen"],
            "parked": [],
            "parked-dependent": ["box"],
        }
        enabled = ["box", "plate", "screen", "case"]
        cases = (
            (["box"], [], ("box",)),
            (["box"], ["box"], ("box", "screen", "case")),
            (["box", "screen"], ["box"], ("box", "screen", "case")),
            (["box", "plate"], ["box"], ("box", "plate", "screen", "case")),
            (["screen"], [], ("screen",)),
            (["screen"], ["screen"], ("screen", "case")),
            (["parked"], [], ("parked",)),
            ([], [], ()),
        )
        with patch.object(runner, "install_dependencies", autospec=True) as setup, \\
                patch.object(runner, "execute_python_tests", autospec=True) as run:
            for selected, seeds, expected in cases:
                with self.subTest(selected=selected, seeds=seeds):
                    self.assertEqual(expected, dependencies.affected_selection(
                        graph, selected, propagate=seeds, enabled=enabled))
            self.assertEqual(("box", "screen", "case"), dependencies.affected_selection(
                graph, ["box"], enabled=enabled))
        setup.assert_not_called()
        run.assert_not_called()

    def test_catalog_disabled_export_bridge_requires_explicit_seed(self):
        # The existing catalog algorithm skips a process-disabled downstream
        # owner unless already in the explicit propagated seed set.
        graph = {
            "assembly": ["disabled"],
            "independent": [],
            "disabled": ["component"],
            "component": [],
        }
        enabled = ["assembly", "independent", "component"]
        cases = (
            (["component"], None, ("component",)),
            (["component", "disabled"], ["component"], ("disabled", "component")),
            (["component", "disabled"], None, ("assembly", "disabled", "component")),
            (["disabled"], [], ("disabled",)),
            (["disabled"], ["disabled"], ("assembly", "disabled")),
        )
        for selected, seeds, expected in cases:
            with self.subTest(selected=selected, seeds=seeds):
                self.assertEqual(expected, dependencies.affected_selection(
                    graph, selected, propagate=seeds, enabled=enabled))
        self.assertEqual(("component", "disabled", "assembly"),
                         dependencies.prerequisite_order(graph, ["assembly"]))

    def test_catalog_selection_rejects_invalid_seeds_and_inactive_graph(self):
        with patch.object(runner, "execute_python_tests", autospec=True) as run:
            for graph, selection, seeds, enabled in (
                ({"a": [], "b": []}, ["a"], ["b"], ["a", "b"]),
                ({"a": [], "b": ["missing"]}, ["a"], ["a"], ["a"]),
                ({"a": [], "b": ["b"]}, ["a"], ["a"], ["a"]),
                ({"a": []}, ["missing"], [], ["a"]),
                ({"a": []}, ["a"], ["a"], ["missing"]),
            ):
                with self.subTest(graph=graph, selection=selection), self.assertRaises(ConfigError):
                    dependencies.affected_selection(
                        graph, selection, propagate=seeds, enabled=enabled)
        run.assert_not_called()
