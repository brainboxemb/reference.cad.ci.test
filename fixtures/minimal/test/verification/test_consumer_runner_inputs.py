"""Verify the installed common runner-input selection with pinned consumer data."""

import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cad_reference_ci import runner
from cad_reference_ci.roots import ConfigError

from consumer_fixture import CONSUMER


# brainboxemb/lib.rs.cad.forge.runtime c946e3f15310a7d1890a2e8d719293e4ef9d8659
RUNTIME_ACTIONS = (
    "validate",
    "python-style",
    "dependencies",
    "unit",
    "forge-inventory",
    "prepare-forge",
    "references",
    "runtime",
    "wasm-forge-build",
    "wasmtime-build",
    "wasmtime-capability-build",
    "wasmtime-resource-build",
    "wasmtime-staged-abi-build",
    "wasmtime-staged-python-build",
    "wasmtime-staged-source-build",
    "wasmtime-source-input-build",
    "validation-guest-build",
    "project-validation-build",
    "project-execution-build",
    "unified-runtime-build",
    "execution-guest-build",
    "git-consumer-build",
    "execution-replay-build",
    "payload-audit-build",
    "large-payload-build",
    "local-examples-build",
    "validation-worker-build",
    "dependency-licenses",
    "release-inventory",
    "diagnostics",
)
RUNTIME_RUST = (
    "unified-runtime-build",
    "project-execution-build",
    "project-validation-build",
    "large-payload-build",
    "payload-audit-build",
    "execution-replay-build",
    "execution-guest-build",
    "git-consumer-build",
    "dependency-licenses",
    "local-examples-build",
    "dependencies",
    "unit",
    "runtime",
    "wasm-forge-build",
    "wasmtime-build",
    "wasmtime-capability-build",
    "wasmtime-resource-build",
    "wasmtime-staged-abi-build",
    "wasmtime-staged-python-build",
    "wasmtime-source-input-build",
    "wasmtime-staged-source-build",
    "validation-guest-build",
    "validation-worker-build",
)

# brainboxemb/tool.cad.forge.remote 6a236ac32bbc6cfce22b17c67fce7bf1191732b3
REMOTE_ACTIONS = (
    "validate",
    "python-style",
    "release-inventory",
    "dependency-licenses",
    "mcp-dependency-refresh",
    "mcp-ui-build",
    "mcp-ui-test",
    "mcp-windows-test",
    "prepare-runtime",
    "dependencies",
    "unit",
    "stub",
    "prepare-forge",
    "prepare-validation",
    "prepare-linked-validation",
    "linked-validation-acceptance",
    "validation-acceptance",
    "validation-comparison",
    "runtime",
    "worker-build",
    "host",
    "staging-host-observe",
    "staging-host-adapter",
    "wasm-cad-lock",
    "wasm-cad-test",
    "wasm-cad-private-test",
    "prepare-wasm-preview",
    "wasm-cad-windows-editor-test",
    "native-test",
    "ui-build",
    "ui-test",
    "desktop-build",
    "desktop-native",
    "desktop-e2e",
    "package-preview",
    "assistant-preview-linux",
    "assistant-preview-windows",
    "package-assistant-preview",
)
REMOTE_RUST = (
    "validation-comparison",
    "dependency-licenses",
    "wasm-cad-lock",
    "wasm-cad-test",
    "wasm-cad-private-test",
    "wasm-cad-windows-editor-test",
    "prepare-wasm-preview",
    "prepare-validation",
    "prepare-linked-validation",
    "mcp-dependency-refresh",
    "mcp-ui-build",
    "mcp-windows-test",
    "dependencies",
    "unit",
    "stub",
    "runtime",
    "worker-build",
    "ui-build",
    "desktop-build",
)

# Consumed runner settings from the same revisions. Product-specific cache
# identity, artifact renaming and provisioning remain outside this helper.
RUNTIME = {
    "actions": dict.fromkeys(RUNTIME_ACTIONS, {}),
    "toolchain": {"rust": "1.99.1",
                  "rustpython_commit": "a38bf3b54f78e3346f5a64e8b1201caeea4cc14b"},
    "runner": {
        "rust_actions": RUNTIME_RUST,
        "cache_inputs": ["ci.yml", "runtime/sources.json", "patches/rustpython/portable.json"],
        "shared_input_cache": {
            "name": "verified-python-blobs-v1", "actions": ["prepare-forge"],
            "paths": [".cache/python-sources"], "identity": ["toolchain.rustpython_commit"],
            "identity_files": ["runtime/sources.json"],
        },
        "input_caches": [{"actions": ["diagnostics"], "paths": [".cache/diagnostics"]}],
        "evidence_paths": ["build/"],
    },
}

REMOTE = {
    "actions": dict.fromkeys(REMOTE_ACTIONS, {}),
    "toolchain": {"rust": "1.99.1"},
    "shared_runtime": {"revision": "09179e826d81de5a29ed687a77e02e8385f6ce8a"},
    "runner": {
        "shared_input_cache": {
            "name": "validation-worker-v1",
            "actions": ["prepare-validation", "prepare-linked-validation", "validation-comparison"],
            "paths": [".cache/validation-worker-targets"],
            "identity": ["shared_runtime.revision", "toolchain.rust"],
        },
        "rust_actions": REMOTE_RUST,
        "cache_inputs": ["ci.yml"],
        "rust_workspaces": [
            {"actions": ["wasm-cad-test", "wasm-cad-private-test", "wasm-cad-windows-editor-test"],
             "paths": ["tests/wasm-cad -> ../../.cache/wasm-cad-target"]},
        ],
        "input_caches": [
            {"actions": ["prepare-forge"], "paths": [".cache/shared-runtime"]},
            {"actions": ["host"], "paths": [".host/*.tar.gz", ".host/*.zip"]},
        ],
        "linux_packages": [
            {"actions": ["runtime", "ui-build", "desktop-build", "mcp-ui-build",
                         "validation-comparison"], "packages": ["libffi-dev"]},
            {"actions": ["ui-build", "desktop-build", "mcp-ui-build", "wasm-cad-test",
                         "validation-comparison"],
             "packages": ["libxkbcommon-dev", "libxkbcommon-x11-dev", "libwayland-dev"]},
            {"actions": ["ui-test", "desktop-e2e", "mcp-ui-test", "wasm-cad-test"],
             "packages": ["libgtk-3-0t64", "libdbus-1-3", "xvfb", "xauth", "xdotool",
                          "xclip", "mesa-vulkan-drivers"]},
        ],
        "evidence_paths": ["build/", "!build/preview/**", "native-control.json",
                           "native-worker-evidence.json", "native-headless-evidence.json",
                           "native-*.png"],
        "artifact": {
            "name": "forge-cad-remote-preview", "actions": ["package-preview",
                                                           "package-assistant-preview"],
            "assistant_name": "forge-cad-remote-assistant-preview",
            "integrated_name": "forge-cad-remote-integrated-preview",
            "paths": ["build/preview/"],
        },
    },
}


class ConsumerRunnerInputAcceptance(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # Controlled fixture bytes, not an assertion about production lock contents.
        self.files = {
            "ci.yml": b"ci-fixture\n",
            "runtime/sources.json": b'{"revision":"fixture"}\n',
            "patches/rustpython/portable.json": b"{}\n",
        }
        for name, data in self.files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        for boundary in ("execute_python_tests", "install_dependencies"):
            patcher = patch.object(runner, boundary, autospec=True)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            self.addCleanup(mock.assert_not_called)
        patcher = patch.object(runner.subprocess, "run")
        process = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(process.assert_not_called)

    def test_existing_runtime_diagnostics_and_fast_runner_inputs(self):
        self.assertTrue(Path(runner.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        key = hashlib.sha256(
            b"ci.yml\0ci-fixture\n"
            b'runtime/sources.json\0{"revision":"fixture"}\n'
            b"patches/rustpython/portable.json\0{}\n").hexdigest()
        expected = {
            "rust_enabled": False, "rust": "1.99.1", "input_key": key,
            "cache_paths": [".cache/diagnostics"], "rust_workspaces": [". -> target"],
            "linux_packages": [], "evidence_paths": ["build/"],
            "artifact_paths": [], "artifact_name": "build",
        }
        self.assertEqual(expected, runner.plan_rust_inputs(
            self.root, RUNTIME, ["validate", "diagnostics"]))
        expected["rust_enabled"] = True
        expected["cache_paths"] = []
        self.assertEqual(expected, runner.plan_rust_inputs(
            self.root, RUNTIME, ["validate", "python-style", "dependencies", "unit"]))
        self.assertEqual(expected, runner.plan_rust_inputs(
            self.root, RUNTIME, ["validate", "dependencies", "unit", "prepare-forge",
                                 "references", "runtime"]))

    def test_existing_remote_desktop_and_fast_runner_inputs(self):
        key = hashlib.sha256(b"ci.yml\0ci-fixture\n").hexdigest()
        expected = {
            "rust_enabled": True, "rust": "1.99.1", "input_key": key,
            "cache_paths": [], "rust_workspaces": [". -> target"], "linux_packages": [],
            "evidence_paths": ["build/", "!build/preview/**", "native-control.json",
                               "native-worker-evidence.json", "native-headless-evidence.json",
                               "native-*.png"],
            "artifact_paths": [], "artifact_name": "forge-cad-remote-preview",
        }
        fast = ["validate", "prepare-runtime", "dependencies", "unit", "stub"]
        self.assertEqual(expected, runner.plan_rust_inputs(self.root, REMOTE, fast))
        desktop = fast + ["prepare-linked-validation", "prepare-forge", "runtime",
                          "desktop-build", "host", "desktop-native", "desktop-e2e",
                          "assistant-preview-linux", "linked-validation-acceptance",
                          "package-assistant-preview"]
        expected["cache_paths"] = [".cache/shared-runtime", ".host/*.tar.gz", ".host/*.zip"]
        expected["linux_packages"] = ["libffi-dev", "libxkbcommon-dev", "libxkbcommon-x11-dev",
                                      "libwayland-dev", "libgtk-3-0t64", "libdbus-1-3",
                                      "xvfb", "xauth", "xdotool", "xclip", "mesa-vulkan-drivers"]
        expected["artifact_paths"] = ["build/preview/"]
        self.assertEqual(expected, runner.plan_rust_inputs(self.root, REMOTE, desktop))
        # The owner may rename assistant artifacts; ordinary selection stays unchanged.
        self.assertEqual("forge-cad-remote-preview", expected["artifact_name"])

    def test_existing_remote_wasm_workspace_and_package_selection(self):
        selected = ["validate", "prepare-runtime", "dependencies", "unit", "stub",
                    "host", "staging-host-adapter", "prepare-forge", "wasm-cad-test"]
        actual = runner.plan_rust_inputs(self.root, REMOTE, selected)
        self.assertEqual([". -> target", "tests/wasm-cad -> ../../.cache/wasm-cad-target"],
                         actual["rust_workspaces"])
        self.assertEqual(["libxkbcommon-dev", "libxkbcommon-x11-dev", "libwayland-dev",
                          "libgtk-3-0t64", "libdbus-1-3", "xvfb", "xauth", "xdotool",
                          "xclip", "mesa-vulkan-drivers"], actual["linux_packages"])
        self.assertEqual([], actual["artifact_paths"])
        self.assertEqual([".cache/shared-runtime", ".host/*.tar.gz", ".host/*.zip"],
                         actual["cache_paths"])

    def test_input_identity_and_invalid_paths_without_product_work(self):
        selected = ["validate"]
        baseline = runner.plan_rust_inputs(self.root, RUNTIME, selected)["input_key"]
        self.assertEqual(baseline, runner.plan_rust_inputs(
            self.root, RUNTIME, selected)["input_key"])
        reordered = copy.deepcopy(RUNTIME)
        reordered["runner"]["cache_inputs"].reverse()
        self.assertNotEqual(baseline, runner.plan_rust_inputs(
            self.root, reordered, selected)["input_key"])
        (self.root / "runtime/sources.json").write_bytes(b"changed")
        self.assertNotEqual(baseline, runner.plan_rust_inputs(
            self.root, RUNTIME, selected)["input_key"])
        (self.root / "alias").symlink_to("ci.yml")
        for path in ("alias", "missing", "../outside", "/absolute"):
            config = copy.deepcopy(RUNTIME)
            config["runner"]["cache_inputs"] = [path]
            with self.subTest(path=path), self.assertRaises(ConfigError):
                runner.plan_rust_inputs(self.root, config, selected)
        invalid = copy.deepcopy(RUNTIME)
        invalid["runner"]["input_caches"][0]["actions"] = ["missing"]
        with self.assertRaises(ConfigError):
            runner.plan_rust_inputs(self.root, invalid, selected)
        with self.assertRaises(ConfigError):
            runner.plan_rust_inputs(self.root, RUNTIME, ["unknown"])


    def test_existing_runtime_shared_cache_identity_includes_declared_file(self):
        actions = ["validate", "prepare-forge", "references"]
        ordinary = runner.plan_rust_inputs(self.root, RUNTIME, actions)["cache_paths"]
        expected = ("1870916475ee129c6d2c23779dfa9267d2b7c6666c84e5874aa4bb5b69ce9ea7",
                    [".cache/python-sources"])
        self.assertEqual(expected, runner.plan_shared_input_cache(
            self.root, RUNTIME, actions, ordinary))
        self.assertEqual(expected, runner.plan_shared_input_cache(
            self.root, RUNTIME, ["diagnostics", *reversed(actions)], [".cache/diagnostics"]))
        (self.root / "ci.yml").write_bytes(b"unrelated")
        self.assertEqual(expected, runner.plan_shared_input_cache(
            self.root, RUNTIME, actions, ordinary))
        (self.root / "runtime/sources.json").write_bytes(b"changed")
        self.assertNotEqual(expected[0], runner.plan_shared_input_cache(
            self.root, RUNTIME, actions, ordinary)[0])
        (self.root / "runtime/sources.json").unlink()
        self.assertEqual(("", []), runner.plan_shared_input_cache(
            self.root, RUNTIME, ["validate"], []))
        with self.assertRaises(ConfigError):
            runner.plan_shared_input_cache(self.root, RUNTIME, actions, ordinary)

    def test_existing_remote_shared_cache_identity_is_independent_of_profile(self):
        expected = ("12b7f37db13925d6452c22171b617e46d7f21b3341600ada98e9b87e284d3fdc",
                    [".cache/validation-worker-targets"])
        for action in ("prepare-validation", "prepare-linked-validation", "validation-comparison"):
            with self.subTest(action=action):
                self.assertEqual(expected, runner.plan_shared_input_cache(
                    self.root, REMOTE, ["validate", action], []))
        (self.root / "ci.yml").write_bytes(b"unrelated")
        self.assertEqual(expected, runner.plan_shared_input_cache(
            self.root, REMOTE, ["validation-comparison"], []))
        for field in ("shared_runtime", "toolchain"):
            config = copy.deepcopy(REMOTE)
            key = "revision" if field == "shared_runtime" else "rust"
            config[field][key] = "changed"
            self.assertNotEqual(expected[0], runner.plan_shared_input_cache(
                self.root, config, ["validation-comparison"], [])[0])
        self.assertEqual(("", []), runner.plan_shared_input_cache(
            self.root, REMOTE, ["validate", "unit", "stub"], []))

    def test_shared_cache_invalid_identity_and_path_metadata_reject(self):
        action = ["prepare-forge"]
        for changes, ordinary in (
                ({"paths": [".cache/python-sources/*"]}, []),
                ({"paths": [".cache/python-sources", ".cache/python-sources"]}, []),
                ({"paths": ["../outside"]}, []),
                ({"identity": ["toolchain.unknown"]}, []),
                ({"identity": []}, []),
                ({"identity_files": ["../outside"]}, []),
                ({"identity_files": ["missing"]}, []),
                ({"actions": ["unknown"]}, []),
                ({}, [".cache"]), ({}, [".cache/python-sources/child"])):
            config = copy.deepcopy(RUNTIME)
            config["runner"]["shared_input_cache"].update(changes)
            with self.subTest(changes=changes, ordinary=ordinary), self.assertRaises(ConfigError):
                runner.plan_shared_input_cache(self.root, config, action, ordinary)
        (self.root / "alias").symlink_to("runtime/sources.json")
        config = copy.deepcopy(RUNTIME)
        config["runner"]["shared_input_cache"]["identity_files"] = ["alias"]
        with self.assertRaises(ConfigError):
            runner.plan_shared_input_cache(self.root, config, action, [])
