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
from cad_reference_run_evidence.scope_report import markdown, scope_report
from time import perf_counter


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
            started = perf_counter()
            performance = scope_report(archive, REPO, 1491288517)
            report_seconds = perf_counter() - started
            self.assertEqual(SEED, performance["archive_commit"])
            self.assertEqual(7, performance["archive_records"])
            local = performance["scopes"]["_local_root"]
            minimal = performance["scopes"]["fixtures/minimal"]
            self.assertEqual((5, 2), (local["attempts"], minimal["attempts"]))
            self.assertEqual({"failure": 1, "success": 4}, local["conclusions"])
            self.assertEqual({"success": 2}, minimal["conclusions"])
            self.assertEqual({"not-recorded": 5}, local["reference_availability_at_collection"])
            self.assertEqual({"not-recorded": 2}, minimal["reference_availability_at_collection"])
            groups = {(scope, group["context"], group["conclusion"]): group
                      for scope, summary in performance["scopes"].items()
                      for group in summary["groups"]}
            expected_groups = {
                ("_local_root", "main", "success"): (2, (60, 61, 62), (57, 58, 59), (2, 2.5, 3)),
                ("_local_root", "pr", "success"): (2, (67, 69, 71), (64, 66, 68), (2, 2.5, 3)),
                ("_local_root", "pr", "failure"): (1, (56, 56, 56), (54, 54, 54), (1, 1, 1)),
                ("fixtures/minimal", "other", "success"): (2, (15, 15.5, 16), (11, 11.5, 12), (2, 2.5, 3)),
            }
            self.assertEqual(set(expected_groups), set(groups))
            for key, (count, wall, elapsed, queue) in expected_groups.items():
                group = groups[key]
                self.assertEqual(count, group["attempts"])
                for metric, values in (("wall_proxy_seconds", wall),
                                       ("job_elapsed_sum_seconds", elapsed),
                                       ("job_queue_sum_seconds", queue),
                                       ("run_queue_seconds", (0, 0, 0)),
                                       ("job_count", (1, 1, 1))):
                    minimum, median, maximum = values
                    self.assertEqual({"samples": count, "missing": 0, "min": minimum,
                                      "median": median, "max": maximum}, group["metrics"][metric])
            rendered = markdown(performance)
            self.assertIn("## _local_root", rendered)
            self.assertIn("## fixtures/minimal", rendered)
            self.assertIn("15.5 [15–16] (2/2)", rendered)
            self.assertEqual(["producer-phase-timing", "runner-setup-time", "LOG-collection-duration"],
                             performance["not_measured"])
            self.assertEqual(SEED, archive.head())
            print(f"LOG scope report: {report_seconds:.3f} s")
            print(rendered)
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
