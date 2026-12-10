"""Verify health on the actual scoped archive and historical run attempts."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.health import health_report, window_health_report
from cad_reference_run_evidence.recovery import recover_local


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

            # The closed historical creation window is independent of the
            # explicit-ID test above and discovers both attempts of a rerun.
            window = window_health_report(archive, client, REPO, 1491288517,
                                          "2026-12-10T17:40:00Z", "2026-12-10T18:00:00Z")
            expected_window = {
                (48610640328, 1): ("present", "fixtures/minimal", "success"),
                (48610584644, 1): ("present", "_local_root", "success"),
                (48610329449, 1): ("missing", "_local_root", "success"),
                (48609979008, 1): ("missing", "fixtures/minimal", "success"),
                (48609969023, 1): ("missing", "fixtures/minimal", "success"),
                (48609774736, 1): ("missing", "_local_root", "success"),
                (48608743703, 1): ("missing", "fixtures/minimal", "success"),
                (48608662348, 1): ("missing", "fixtures/minimal", "cancelled"),
                (48608471625, 1): ("missing", "fixtures/minimal", "failure"),
                (48608471625, 2): ("missing", "fixtures/minimal", "failure"),
                (48608228419, 1): ("missing", "fixtures/minimal", "success"),
            }
            self.assertEqual("run-creation-window", window["coverage"])
            self.assertEqual({"start": "2026-12-10T17:40:00Z",
                              "end": "2026-12-10T18:00:00Z", "inclusive": True,
                              "listed_runs": 21, "eligible_runs": 10, "excluded_runs": 11},
                             window["window"])
            self.assertEqual(expected_window,
                             {(row["run_id"], row["attempt"]):
                              (row["status"], row.get("scope"), row.get("conclusion"))
                              for row in window["attempts"]})
            self.assertTrue(window["archive_integrity"])
            self.assertFalse(window["recovery_blocked"])
            self.assertEqual(9, len(window["recovery_plan"]))
            self.assertEqual(SEED, archive.head())
            empty = window_health_report(archive, client, REPO, 1491288517,
                                         "2025-01-01T00:00:00Z", "2025-01-01T00:00:01Z")
            self.assertTrue(empty["archive_integrity"])
            self.assertEqual(0, empty["window"]["listed_runs"])
            self.assertEqual([], empty["attempts"])
            self.assertEqual([], empty["recovery_plan"])
            self.assertEqual(SEED, archive.head())
            print("LOG window discovery:", json.dumps(window, sort_keys=True))

            # Reuse the same isolated archive; the health report is not a
            # write authorization. Recovery rechecks source and archive state.
            run_ids = sorted({run for (run, _), (status, _, _) in EXPECTED.items()
                              if status == "missing"})
            revision = os.environ["COLLECTOR_SHA"]
            recovered = recover_local(archive, client, REPO, 1491288517, run_ids, revision)
            self.assertEqual("completed", recovered["status"])
            self.assertEqual(5, recovered["planned_attempts"])
            self.assertEqual(SEED, recovered["initial_commit"])
            self.assertEqual(5, len(recovered["appended"]))
            final = recovered["final_commit"]
            self.assertNotEqual(SEED, final)

            def read(commit, path):
                return subprocess.check_output(
                    ["git", "-C", str(repo), "show", f"{commit}:{path}"])

            original = json.loads(read(SEED, "index.json"))
            updated = json.loads(read(final, "index.json"))
            self.assertEqual(12, len(updated["runs"]))
            for key, entry in original["runs"].items():
                self.assertEqual(entry, updated["runs"][key])
                prefix = entry["path"] + "/"
                manifest = read(SEED, prefix + "manifest.json")
                self.assertEqual(manifest, read(final, prefix + "manifest.json"))
                for member in json.loads(manifest)["files"]:
                    self.assertEqual(read(SEED, prefix + member["path"]),
                                     read(final, prefix + member["path"]))
            for (run, attempt), (status, scope, outcome) in EXPECTED.items():
                if status != "missing":
                    continue
                entry = updated["runs"][f"1491288517/{run}/{attempt}"]
                self.assertTrue(entry["path"].startswith(scope + "/runs/"))
                manifest = json.loads(read(final, entry["path"] + "/manifest.json"))
                self.assertEqual((run, attempt, outcome, revision),
                                 tuple(manifest[k] for k in ("run_id", "attempt", "conclusion",
                                                             "collector_revision")))
                self.assertEqual("github-observed-metadata-only", manifest["publication_profile"])
                results = json.loads(read(final, entry["path"] + "/results.json"))
                self.assertTrue(results["jobs_inventory_complete"])
                self.assertIsNone(results["producer_results"])
                self.assertFalse(results["raw_logs"]["retained"])
            for scope, count in (("_local_root", 6), ("fixtures/minimal", 6)):
                index = json.loads(read(final, scope + "/index.json"))
                self.assertEqual(count, len(index["runs"]))
                self.assertEqual({key: entry for key, entry in updated["runs"].items()
                                  if entry["path"].startswith(scope + "/")}, index["runs"])
            repeat = recover_local(archive, client, REPO, 1491288517, run_ids, revision)
            self.assertEqual("completed", repeat["status"])
            self.assertEqual(0, repeat["planned_attempts"])
            self.assertEqual([], repeat["appended"])
            self.assertEqual(final, repeat["final_commit"])
            self.assertEqual(final, archive.head())
            print("Local LOG recovery:", json.dumps(recovered, sort_keys=True))
            print("Local LOG recovery repeat:", json.dumps(repeat, sort_keys=True))
