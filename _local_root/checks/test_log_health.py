"""Verify health on the actual scoped archive and historical run attempts."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.health import health_report


REPO = "brainboxemb/reference.cad.ci.test"
SEED = "1565637d8cfa9cc43f21842d75d649f099a304d8"
SCOPES = (".github/workflows/ci.yml=_local_root",
          ".github/workflows/scenario.yml=fixtures/minimal")
# Actual archived and pre-activation historical attempts. LOG itself is excluded.
EXPECTED = {
    (48610584644, 1): ("present", "_local_root", "success"),
    (48610640328, 1): ("present", "fixtures/minimal", "success"),
    (48613642747, 1): ("present", "_local_root", "failure"),
    (48614483188, 1): ("present", "_local_root", "success"),
    (48614529778, 1): ("present", "fixtures/minimal", "success"),
    (48606490254, 1): ("missing", "_local_root", "success"),
    (48608228419, 1): ("missing", "fixtures/minimal", "success"),
    (48608471625, 1): ("missing", "fixtures/minimal", "failure"),
    (48608471625, 2): ("missing", "fixtures/minimal", "failure"),
    (48608662348, 1): ("missing", "fixtures/minimal", "cancelled"),
    (48614597390, 1): ("ineligible", None, None),
}


class LogHealthAcceptance(unittest.TestCase):
    def test_scoped_archive_and_missing_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "archive.git"
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "fetch", "--no-tags",
                            f"https://github.com/{REPO}.git", SEED], check=True)
            subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/log", SEED],
                           check=True)
            archive = LocalArchive(repo, scopes=SCOPES)
            client = GitHub(REPO, os.environ["GH_TOKEN"])
            report = health_report(archive, client, REPO, 1491288517,
                                   sorted({run for run, _ in EXPECTED}))
            self.assertEqual(SEED, report["archive_commit"])
            self.assertEqual(7, report["archive_records"])
            self.assertTrue(report["archive_integrity"])
            self.assertFalse(report["recovery_blocked"])
            actual = {(row["run_id"], row["attempt"]):
                      (row["status"], row.get("scope"), row.get("conclusion"))
                      for row in report["attempts"]}
            self.assertEqual(EXPECTED, actual)
            self.assertEqual({(run, attempt, scope) for (run, attempt),
                              (status, scope, _) in EXPECTED.items() if status == "missing"},
                             {(row["run_id"], row["attempt"], row["scope"])
                              for row in report["recovery_plan"]})
            self.assertEqual(SEED, archive.head())
            print("LOG health:", json.dumps(report, sort_keys=True))
