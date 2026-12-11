"""Verify installed shared profile decisions against existing Rust consumers."""

from pathlib import Path
import unittest
from unittest.mock import patch

from cad_reference_ci import profiles, runner
from cad_reference_ci.roots import ConfigError

from consumer_fixture import CONSUMER


# Normalized profile declarations from the exact revisions in CI requirements:
# lib.rs.cad.forge.runtime c946e3f15310a7d1890a2e8d719293e4ef9d8659
RUNTIME = {
    "selected_profile": "fast",
    "extended_profile": "extended",
    "profiles": {
        "fast": {"actions": ["python-style", "unit"], "platforms": ["linux"]},
        "runtime": {"actions": ["runtime"], "platforms": ["linux"]},
        "extended": {
            "actions": ["python-style", "runtime", "wasmtime-resource-build",
                        "wasmtime-source-input-build", "wasmtime-staged-python-build",
                        "wasmtime-staged-source-build", "validation-worker-build",
                        "project-execution-build", "unified-runtime-build"],
            "platforms": ["linux", "windows"],
            "secondary_profile": "validation-worker-extended-platform",
        },
        "validation-worker-extended-platform": {
            "actions": ["runtime", "validation-worker-build", "project-execution-build",
                        "unified-runtime-build"],
            "platforms": ["linux"],
        },
        "qualify": {"actions": ["runtime"], "platforms": ["linux", "windows", "macos"],
                    "secondary_profile": "runtime"},
    },
}

# tool.cad.forge.remote 6a236ac32bbc6cfce22b17c67fce7bf1191732b3
REMOTE = {
    "selected_profile": "fast",
    "extended_profile": "assistant-preview",
    "profiles": {
        "fast": {"actions": ["stub"], "platforms": ["linux"]},
        "assistant-preview": {
            "actions": ["stub", "prepare-linked-validation", "assistant-preview-linux",
                        "linked-validation-acceptance", "package-assistant-preview"],
            "platforms": ["linux", "windows"], "secondary_profile": "assistant-preview-win",
            "gui": True,
        },
        "assistant-preview-win": {
            "actions": ["stub", "prepare-linked-validation", "assistant-preview-windows",
                        "linked-validation-acceptance", "package-assistant-preview"],
            "platforms": ["linux"],
        },
        "platform": {"actions": ["package-preview"], "platforms": ["linux"]},
        "qualify": {"actions": ["desktop-e2e", "package-preview"],
                    "platforms": ["linux", "windows", "macos"],
                    "secondary_profile": "platform", "gui": True},
    },
}


# Action prerequisites from the same pinned ci.yml (commands remain product-owned).
RUNTIME["actions"] = {
    "validate": {"needs": []},
    "python-style": {"needs": ["validate"]},
    "dependencies": {"needs": ["validate"]},
    "unit": {"needs": ["dependencies"]},
    "forge-inventory": {"needs": ["validate"]},
    "prepare-forge": {"needs": ["validate"]},
    "references": {"needs": ["prepare-forge"]},
    "runtime": {"needs": ["unit","references"]},
    "wasm-forge-build": {"needs": ["references"]},
    "wasmtime-build": {"needs": ["wasm-forge-build"]},
    "wasmtime-capability-build": {"needs": ["references"]},
    "wasmtime-resource-build": {"needs": ["references"]},
    "wasmtime-staged-abi-build": {"needs": ["validate"]},
    "wasmtime-staged-python-build": {"needs": ["prepare-forge"]},
    "wasmtime-staged-source-build": {"needs": ["prepare-forge"]},
    "wasmtime-source-input-build": {"needs": ["references"]},
    "validation-guest-build": {"needs": ["prepare-forge"]},
    "project-validation-build": {"needs": ["prepare-forge","unit","python-style"]},
    "project-execution-build": {"needs": ["prepare-forge","unit","python-style"]},
    "unified-runtime-build": {"needs": ["python-style","unit","prepare-forge"]},
    "execution-guest-build": {"needs": ["prepare-forge"]},
    "git-consumer-build": {"needs": ["validation-guest-build","execution-guest-build"]},
    "execution-replay-build": {"needs": ["validation-guest-build","execution-guest-build"]},
    "payload-audit-build": {"needs": ["validation-guest-build","execution-guest-build"]},
    "large-payload-build": {"needs": ["validation-guest-build","execution-guest-build"]},
    "local-examples-build": {"needs": ["validation-guest-build"]},
    "validation-worker-build": {"needs": ["prepare-forge"]},
    "dependency-licenses": {"needs": ["validate"]},
    "release-inventory": {"needs": ["validate"]},
    "diagnostics": {"needs": ["validate"]},
}

# Action prerequisites from the same pinned ci.yml (commands remain product-owned).
REMOTE["actions"] = {
    "validate": {"needs": []},
    "python-style": {"needs": []},
    "release-inventory": {"needs": ["validate"]},
    "dependency-licenses": {"needs": ["dependencies"]},
    "mcp-dependency-refresh": {"needs": ["prepare-runtime"]},
    "mcp-ui-build": {"needs": ["stub"]},
    "mcp-ui-test": {"needs": ["mcp-ui-build"]},
    "mcp-windows-test": {"needs": ["mcp-ui-build"]},
    "prepare-runtime": {"needs": ["validate"]},
    "dependencies": {"needs": ["prepare-runtime"]},
    "unit": {"needs": ["dependencies"]},
    "stub": {"needs": ["unit"]},
    "prepare-forge": {"needs": ["prepare-runtime"]},
    "prepare-validation": {"needs": ["prepare-runtime"]},
    "prepare-linked-validation": {"needs": ["prepare-runtime"]},
    "linked-validation-acceptance": {"needs": []},
    "validation-acceptance": {"needs": []},
    "validation-comparison": {"needs": ["stub"]},
    "runtime": {"needs": ["stub","prepare-forge"]},
    "worker-build": {"needs": ["runtime"]},
    "host": {"needs": ["validate"]},
    "staging-host-observe": {"needs": ["host"]},
    "staging-host-adapter": {"needs": ["stub","host"]},
    "wasm-cad-lock": {"needs": ["prepare-runtime"]},
    "wasm-cad-test": {"needs": ["staging-host-adapter","prepare-forge"]},
    "wasm-cad-private-test": {"needs": ["staging-host-adapter","prepare-forge"]},
    "prepare-wasm-preview": {"needs": ["prepare-linked-validation","prepare-forge"]},
    "wasm-cad-windows-editor-test": {"needs": ["staging-host-adapter","prepare-forge","desktop-build"]},
    "native-test": {"needs": ["worker-build","host"]},
    "ui-build": {"needs": ["stub"]},
    "ui-test": {"needs": ["ui-build"]},
    "desktop-build": {"needs": ["runtime"]},
    "desktop-native": {"needs": ["desktop-build","host"]},
    "desktop-e2e": {"needs": ["desktop-native"]},
    "package-preview": {"needs": ["desktop-native"]},
    "assistant-preview-linux": {"needs": ["desktop-e2e"]},
    "assistant-preview-windows": {"needs": ["desktop-native"]},
    "package-assistant-preview": {"needs": ["desktop-native"]},
}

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
