"""Independent read-only qualification on actual GitHub metadata and local remote."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from run_observation import observed_context

from cad_reference_run_evidence.publish import RemoteArchive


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
