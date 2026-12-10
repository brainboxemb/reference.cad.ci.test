"""Independent acceptance using actual collected historical run records."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.archive import LocalArchive


class LogArchiveAcceptance(unittest.TestCase):
    def test_append_real_records_and_repeat_without_overwriting(self):
        records = sorted([*Path("log").iterdir(), *Path("log-receipt").iterdir(),
                          *Path("log-plan").iterdir()])
        self.assertEqual(4, len(records))
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "archive.git"
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            archive = LocalArchive(repo)
            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args])
            for record in records:
                result = archive.append(record)
                self.assertEqual("appended", result["status"])
            head = archive.head()
            self.assertEqual(4, int(git("rev-list", "--count", head)))
            index = json.loads(git("show", head + ":index.json"))
            self.assertEqual(4, len(index["runs"]))
            for record in records:
                manifest = json.loads((record / "manifest.json").read_text())
                key = "/".join(str(manifest[k]) for k in ("repository_id", "run_id", "attempt"))
                entry = index["runs"][key]
                self.assertEqual("runs/" + record.name, entry["path"])
                for member in record.iterdir():
                    self.assertEqual(member.read_bytes(), git("show",
                        head + ":" + entry["path"] + "/" + member.name))
                self.assertEqual("unchanged", archive.append(record)["status"])
                self.assertEqual(head, archive.head())
            self.assertEqual("refs/heads/log", git("for-each-ref",
                "--format=%(refname)").decode().strip())
