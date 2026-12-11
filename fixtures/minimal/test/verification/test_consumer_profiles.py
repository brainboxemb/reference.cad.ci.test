"""Verify installed shared profile decisions against existing Rust consumers."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from cad_reference_ci import profiles, runner
from cad_reference_ci.roots import ConfigError

from consumer_fixture import CONSUMER


# Exact consumed profile/action fields from the two pinned source revisions.
# Expected action lists were derived from the existing product request traversal.
_DATA = json.loads((Path(__file__).parent / "data/rust_profiles.json").read_text(
    encoding="utf-8"))
RUNTIME = _DATA["runtime"]["config"]
REMOTE = _DATA["remote"]["config"]


class ConsumerProfileAcceptance(unittest.TestCase):
    def setUp(self):
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)

    def test_existing_ordinary_and_extended_profiles_are_not_universal(self):
        self.assertTrue(Path(profiles.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        for config, extended in ((RUNTIME, "extended"), (REMOTE, "assistant-preview")):
            with self.subTest(extended=extended):
                self.assertEqual("fast", profiles.ci_profile(config))
                self.assertEqual("qualify", profiles.ci_profile(config, "qualify"))
                self.assertEqual(extended, profiles.ci_profile(config, extended=True))
                self.assertEqual([], profiles.secondary_runners(config, "fast"))
                self.assertEqual(["windows-latest"],
                                 profiles.secondary_runners(config, extended))
                for override in ("fast", extended, "qualify"):
                    with self.assertRaises(ConfigError):
                        profiles.ci_profile(config, override, True)

    def test_product_specific_secondary_selection(self):
        for config, extended, secondary, expected_actions in (
                (RUNTIME, "extended", "validation-worker-extended-platform",
                 ["runtime", "validation-worker-build", "project-execution-build",
                  "unified-runtime-build"]),
                (REMOTE, "assistant-preview", "assistant-preview-win",
                 ["stub", "prepare-linked-validation", "assistant-preview-windows",
                  "linked-validation-acceptance", "package-assistant-preview"])):
            with self.subTest(extended=extended):
                with patch.object(profiles.platform, "system", return_value="Linux"):
                    self.assertEqual(extended, profiles.dispatch_profile(
                        config, extended, "ubuntu-latest"))
                with patch.object(profiles.platform, "system", return_value="Windows"):
                    actual = profiles.dispatch_profile(config, extended, "windows-latest")
                    self.assertEqual(secondary, actual)
                    self.assertEqual(expected_actions, config["profiles"][actual]["actions"])
                    self.assertEqual(secondary, profiles.dispatch_profile(
                        config, secondary, "windows-latest"))
                    with self.assertRaisesRegex(ConfigError, "does not support"):
                        profiles.dispatch_profile(config, "fast", "windows-latest")

    def test_existing_cross_platform_matrix_and_dispatch(self):
        for config, secondary in ((RUNTIME, "runtime"), (REMOTE, "platform")):
            with self.subTest(secondary=secondary):
                self.assertEqual(["windows-latest", "macos-latest"],
                                 profiles.secondary_runners(config, "qualify"))
                for target, system in (("windows-latest", "Windows"),
                                       ("macos-latest", "Darwin")):
                    with patch.object(profiles.platform, "system", return_value=system):
                        self.assertEqual(secondary, profiles.dispatch_profile(
                            config, "qualify", target))
                        self.assertEqual(secondary, profiles.dispatch_profile(
                            config, secondary, target))
                    with patch.object(profiles.platform, "system", return_value="Linux"):
                        with self.assertRaisesRegex(ConfigError, "Runner mismatch"):
                            profiles.dispatch_profile(config, "qualify", target)

    def test_local_request_and_invalid_runner_do_not_start_work(self):
        with patch.object(profiles.platform, "system") as system:
            for config in (RUNTIME, REMOTE):
                self.assertEqual("fast", profiles.dispatch_profile(config))
                self.assertEqual("qualify", profiles.dispatch_profile(config, "qualify"))
                with self.assertRaises(ConfigError):
                    profiles.ci_profile(config, "missing")
                with self.assertRaises(ConfigError):
                    profiles.dispatch_profile(config, "fast", "unknown")
            system.assert_not_called()


    def test_existing_product_action_order_after_platform_selection(self):
        cases = (
            (RUNTIME, "fast",
             ["validate", "python-style", "dependencies", "unit"]),
            (RUNTIME, "extended",
             ["validate", "python-style", "dependencies", "unit", "prepare-forge",
              "references", "runtime", "wasmtime-resource-build",
              "wasmtime-source-input-build", "wasmtime-staged-python-build",
              "wasmtime-staged-source-build", "validation-worker-build",
              "project-execution-build", "unified-runtime-build"]),
            (RUNTIME, "validation-worker-extended-platform",
             ["validate", "dependencies", "unit", "prepare-forge", "references",
              "runtime", "validation-worker-build", "python-style",
              "project-execution-build", "unified-runtime-build"]),
            (REMOTE, "fast",
             ["validate", "prepare-runtime", "dependencies", "unit", "stub"]),
            (REMOTE, "assistant-preview",
             ["validate", "prepare-runtime", "dependencies", "unit", "stub",
              "prepare-linked-validation", "prepare-forge", "runtime",
              "desktop-build", "host", "desktop-native", "desktop-e2e",
              "assistant-preview-linux", "linked-validation-acceptance",
              "package-assistant-preview"]),
            (REMOTE, "assistant-preview-win",
             ["validate", "prepare-runtime", "dependencies", "unit", "stub",
              "prepare-linked-validation", "prepare-forge", "runtime",
              "desktop-build", "host", "desktop-native",
              "assistant-preview-windows", "linked-validation-acceptance",
              "package-assistant-preview"]),
        )
        for config, name, expected in cases:
            with self.subTest(profile=name):
                self.assertEqual(expected, profiles.profile_actions(config, name))
                self.assertEqual(len(expected), len(set(expected)))
        for config, expected in ((RUNTIME, cases[2][2]), (REMOTE, cases[5][2])):
            selected = profiles.ci_profile(config, extended=True)
            with patch.object(profiles.platform, "system", return_value="Windows"):
                selected = profiles.dispatch_profile(config, selected, "windows-latest")
            self.assertEqual(expected, profiles.profile_actions(config, selected))

    def test_existing_declaration_priority_remains_available(self):
        from cad_reference_ci.dependencies import prerequisite_order
        needs = {"first": [], "second": [], "local": ["first"],
                 "remote": ["second", "first"]}
        self.assertEqual(("first", "second", "local", "remote"),
                         prerequisite_order(needs, ["remote", "local"]))
        self.assertEqual(("second", "first", "remote", "local"),
                         prerequisite_order(needs, ["remote", "local"], requested_order=True))


    def test_complete_pinned_profile_inventory_preserves_action_and_platform_order(self):
        for product, count, cross_count in (("runtime", 45, 15), ("remote", 35, 11)):
            fixture = _DATA[product]
            config = fixture["config"]
            expected = fixture["expected"]
            self.assertEqual(count, len(config["profiles"]))
            self.assertEqual(set(config["profiles"]), set(expected))
            self.assertEqual(cross_count, sum(bool(row["secondary_runners"])
                                             for row in expected.values()))
            for name, spec in config["profiles"].items():
                with self.subTest(product=product, profile=name):
                    self.assertEqual(name, profiles.ci_profile(config, name))
                    self.assertEqual(expected[name]["actions"],
                                     profiles.profile_actions(config, name))
                    self.assertEqual(expected[name]["secondary_runners"],
                                     profiles.secondary_runners(config, name))
                    with patch.object(profiles.platform, "system", return_value="Linux"):
                        self.assertEqual(name, profiles.dispatch_profile(
                            config, name, "ubuntu-latest"))
                    for target in expected[name]["secondary_runners"]:
                        system = {"windows-latest": "Windows", "macos-latest": "Darwin"}[target]
                        secondary = spec["secondary_profile"]
                        with patch.object(profiles.platform, "system", return_value=system):
                            self.assertEqual(secondary, profiles.dispatch_profile(
                                config, name, target))
                            self.assertEqual(secondary, profiles.dispatch_profile(
                                config, secondary, target))
                            self.assertEqual(expected[secondary]["actions"],
                                             profiles.profile_actions(config, secondary))
