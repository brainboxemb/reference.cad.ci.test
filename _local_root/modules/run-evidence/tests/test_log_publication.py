"""Independent read-only qualification on actual GitHub metadata and local remote."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from run_observation import observed_context

from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.publish import RemoteArchive, append_metadata, collect_projections


class PublicationAcceptance(unittest.TestCase):
    def test_public_candidate_and_remote_archive(self):
        names = list(Path("log-public").iterdir())
        self.assertEqual(1, len(names))
        record = names[0]
        manifest = json.loads((record / "manifest.json").read_text())
        self.assertEqual(f"20261210T143444Z_0037s_{observed_context(48569491099)}_ci_48569491099_a1", record.name)
        self.assertEqual(48569491099, manifest["run_id"])
        self.assertEqual("github-observed-metadata-only", manifest["publication_profile"])
        self.assertIsNone(manifest["head_ref"])
        self.assertIsNone(manifest["pr_association"])
        self.assertFalse((record / "producer-receipt.json").exists())
        self.assertEqual("not-collected",
                         json.loads((record / "configuration.json").read_text())["availability"])
        self.assertFalse(json.loads((record / "results.json").read_text())["raw_logs"]["retained"])
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "remote.git"
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            publisher = RemoteArchive(str(repo))
            first = publisher.append(record)
            self.assertEqual("appended", first["status"])
            self.assertEqual("unchanged", publisher.append(record)["status"])
            index = json.loads(subprocess.check_output(
                ["git", "-C", str(repo), "show", first["commit"] + ":index.json"]))
            self.assertEqual(1, len(index["runs"]))
            self.assertEqual(record.read_bytes() if record.is_file() else (record / "manifest.json").read_bytes(),
                subprocess.check_output(["git", "-C", str(repo), "show",
                    first["commit"] + ":runs/" + record.name + "/manifest.json"]))

    def test_own_ci_artifact_reference_is_public_metadata_only(self):
        repository = "brainboxemb/reference.cad.ci.test"
        client = GitHub(repository, os.environ["GH_TOKEN"])
        metadata, diagnostics = collect_projections(client, repository, 48610584644, 1,
                                                    collect_reference=True)
        self.assertIsNone(diagnostics)
        expected = {"kind": "acceptance-timing", "availability": "available",
                    "basis": "github-api-run-link-name-and-creation-window",
                    "content_verified": False, "artifact_id": 16436780781,
                    "digest": "sha256:94087f7158a0c2b3ce5989d5a24440bdff9a5b6a510ab70c29cdeebe3339462d",
                    "size_in_bytes": 511, "created_at": "2026-12-10T17:59:23Z",
                    "expires_at": "2027-03-10T17:58:25Z"}
        self.assertEqual(expected, metadata["manifest.json"]["diagnostic_artifact"])
        self.assertIsNone(metadata["results.json"]["producer_results"])
        self.assertNotIn("suite", metadata["timing.json"])
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "remote.git"
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            publisher = RemoteArchive(str(repo), scopes=(".github/workflows/ci.yml=_local_root",))
            result = append_metadata(publisher, metadata, os.environ["COLLECTOR_SHA"])
            self.assertEqual("appended", result["status"])
            self.assertTrue(result["path"].startswith("_local_root/runs/"))
            manifest = json.loads(subprocess.check_output(
                ["git", "-C", str(repo), "show", result["commit"] + ":" +
                 result["path"] + "/manifest.json"]))
            self.assertEqual(expected, manifest["diagnostic_artifact"])
            self.assertEqual("unchanged", append_metadata(
                publisher, metadata, os.environ["COLLECTOR_SHA"])["status"])
