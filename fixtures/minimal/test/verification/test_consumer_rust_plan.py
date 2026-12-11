"""Cross-check the already verified shared Rust planning functions together."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import profiles, runner

from test_consumer_profiles import RUNTIME as RUNTIME_PROFILES, REMOTE as REMOTE_PROFILES
from test_consumer_runner_inputs import RUNTIME as RUNTIME_RUNNER, REMOTE as REMOTE_RUNNER


class CombinedRustPlanningAcceptance(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, data in (
                ("ci.yml", b"fixture\n"),
                ("runtime/sources.json", b'{"revision":"fixture"}\n'),
                ("patches/rustpython/portable.json", b"{}\n")):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def test_selected_profile_actions_and_runner_inputs_are_one_pipeline(self):
        cases = (
            (RUNTIME_PROFILES, RUNTIME_RUNNER, False, "Linux", "ubuntu-latest",
             "fast", ["validate", "python-style", "dependencies", "unit"],
             [], [], []),
            (RUNTIME_PROFILES, RUNTIME_RUNNER, True, "Windows", "windows-latest",
             "validation-worker-extended-platform",
             ["validate", "dependencies", "unit", "prepare-forge", "references",
              "runtime", "validation-worker-build", "python-style",
              "project-execution-build", "unified-runtime-build"],
             [], [], []),
            (REMOTE_PROFILES, REMOTE_RUNNER, True, "Linux", "ubuntu-latest",
             "assistant-preview",
             ["validate", "prepare-runtime", "dependencies", "unit", "stub",
              "prepare-linked-validation", "prepare-forge", "runtime",
              "desktop-build", "host", "desktop-native", "desktop-e2e",
              "assistant-preview-linux", "linked-validation-acceptance",
              "package-assistant-preview"],
             [".cache/shared-runtime", ".host/*.tar.gz", ".host/*.zip"],
             ["libffi-dev", "libxkbcommon-dev", "libxkbcommon-x11-dev",
              "libwayland-dev", "libgtk-3-0t64", "libdbus-1-3", "xvfb", "xauth",
              "xdotool", "xclip", "mesa-vulkan-drivers"],
             ["build/preview/"]),
            (REMOTE_PROFILES, REMOTE_RUNNER, True, "Windows", "windows-latest",
             "assistant-preview-win",
             ["validate", "prepare-runtime", "dependencies", "unit", "stub",
              "prepare-linked-validation", "prepare-forge", "runtime",
              "desktop-build", "host", "desktop-native",
              "assistant-preview-windows", "linked-validation-acceptance",
              "package-assistant-preview"],
             [".cache/shared-runtime", ".host/*.tar.gz", ".host/*.zip"],
             ["libffi-dev", "libxkbcommon-dev", "libxkbcommon-x11-dev", "libwayland-dev"],
             ["build/preview/"]),
        )
        with patch.object(runner.subprocess, "run") as process:
            for (profile_config, runner_config, extended, system, target, expected_profile,
                 expected_actions, expected_caches, expected_packages, expected_artifacts) in cases:
                with self.subTest(profile=expected_profile):
                    config = {**runner_config, **profile_config}
                    ordinary = profiles.ci_profile(config, extended=extended)
                    with patch.object(profiles.platform, "system", return_value=system):
                        selected = profiles.dispatch_profile(config, ordinary, target)
                    actions = profiles.profile_actions(config, selected)
                    inputs = runner.plan_rust_inputs(self.root, config, actions)
                    self.assertEqual(expected_profile, selected)
                    self.assertEqual(expected_actions, actions)
                    self.assertEqual(expected_caches, inputs["cache_paths"])
                    self.assertEqual(expected_packages, inputs["linux_packages"])
                    self.assertEqual(expected_artifacts, inputs["artifact_paths"])
                    self.assertTrue(inputs["rust_enabled"])
                    shared = runner.plan_shared_input_cache(
                        self.root, config, actions, inputs["cache_paths"])
                    expected_shared = {
                        "fast": ("", []),
                        "validation-worker-extended-platform": (
                            "1870916475ee129c6d2c23779dfa9267d2b7c6666c84e5874aa4bb5b69ce9ea7",
                            [".cache/python-sources"]),
                        "assistant-preview": (
                            "12b7f37db13925d6452c22171b617e46d7f21b3341600ada98e9b87e284d3fdc",
                            [".cache/validation-worker-targets"]),
                        "assistant-preview-win": (
                            "12b7f37db13925d6452c22171b617e46d7f21b3341600ada98e9b87e284d3fdc",
                            [".cache/validation-worker-targets"]),
                    }[expected_profile]
                    self.assertEqual(expected_shared, shared)
        process.assert_not_called()
