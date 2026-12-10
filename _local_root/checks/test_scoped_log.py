"""Verify the archive layout migration on the actual historical LOG commit."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.publish import RemoteArchive, append_metadata, collect_public


REPO = "brainboxemb/reference.cad.ci.test"
SEED = "8394e4ddbf20db20a452bda2549dd1cd5638c8e6"
SCOPES = (".github/workflows/ci.yml=_local_root",
          ".github/workflows/scenario.yml=fixtures/minimal")
EXPECTED = {
    "1491288517/48610584644/1": ("_local_root",
        "968dc2071273031fa805d36d8dac1a1736c3e07cb6c85afbf881fa9cd243c2f6"),
    "1491288517/48610640328/1": ("fixtures/minimal",
        "0c781f7e6001f827459e9dda57129500e5681cda16ca9b41c7c57e31b99ecf95"),
}


class ScopedLogAcceptance(unittest.TestCase):
    def test_actual_archive_migration_and_independent_scope_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            remote = Path(tmp) / "archive.git"
            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)

            def git(*args):
                return subprocess.check_output(["git", "-C", str(remote), *args])

            git("fetch", "--no-tags", "--depth=1", f"https://github.com/{REPO}.git", SEED)
            git("update-ref", "refs/heads/log", SEED)

            def read(commit, path):
                return git("show", f"{commit}:{path}")

            original = json.loads(read(SEED, "index.json"))
            self.assertEqual(set(EXPECTED), set(original["runs"]))
            for key, (_, digest) in EXPECTED.items():
                self.assertEqual(digest, original["runs"][key]["manifest_sha256"])

            def collect(run):
                client = GitHub(REPO, os.environ["GH_TOKEN"])
                return collect_public(client, REPO, run, 1)

            # Existing actual attempts, not fabricated producer results.
            with ThreadPoolExecutor(max_workers=2) as pool:
                rows = list(pool.map(collect, (48606490254, 48608228419)))
            publisher = RemoteArchive(str(remote), scopes=SCOPES)
            revision = os.environ["COLLECTOR_SHA"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda row: append_metadata(publisher, row, revision), rows))
            self.assertEqual(["appended", "appended"], [r["status"] for r in results])
            final = git("rev-parse", "refs/heads/log").decode().strip()
            index = json.loads(read(final, "index.json"))
            self.assertEqual(set(EXPECTED) | {"1491288517/48606490254/1", "1491288517/48608228419/1"},
                             set(index["runs"]))
            for key, (scope, digest) in EXPECTED.items():
                old = original["runs"][key]["path"]
                new = index["runs"][key]["path"]
                self.assertEqual(scope + "/" + old, new)
                manifest = read(SEED, old + "/manifest.json")
                self.assertEqual(digest, hashlib.sha256(manifest).hexdigest())
                self.assertEqual(manifest, read(final, new + "/manifest.json"))
                self.assertEqual(digest, index["runs"][key]["manifest_sha256"])
                for member in json.loads(manifest)["files"]:
                    self.assertEqual(read(SEED, old + "/" + member["path"]),
                                     read(final, new + "/" + member["path"]))

            expected = {"_local_root": {"1491288517/48610584644/1", "1491288517/48606490254/1"},
                        "fixtures/minimal": {"1491288517/48610640328/1", "1491288517/48608228419/1"}}
            for scope, keys in expected.items():
                subset = json.loads(read(final, scope + "/index.json"))
                self.assertEqual(keys, set(subset["runs"]))
                self.assertEqual({k: index["runs"][k] for k in keys}, subset["runs"])
                self.assertTrue(all(entry["path"].startswith(scope + "/runs/")
                                    for entry in subset["runs"].values()))
            self.assertEqual(dict(item.split("=") for item in SCOPES),
                             json.loads(read(final, "scope-map.json")))
            paths = git("ls-tree", "-r", "--name-only", final).decode().splitlines()
            self.assertFalse(any(path.startswith("runs/") for path in paths))
            subprocess.run(["git", "-C", str(remote), "merge-base", "--is-ancestor", SEED, final],
                           check=True)
            for row in rows:
                self.assertEqual("unchanged", append_metadata(publisher, row, revision)["status"])
            self.assertEqual(final, git("rev-parse", "refs/heads/log").decode().strip())
