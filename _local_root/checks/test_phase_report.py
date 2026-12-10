"""Read the actual two reference-bearing LOG records without modifying the ref."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter
import unittest
from zipfile import ZipFile

from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.phase_report import phase_report


REPO = "brainboxemb/reference.cad.ci.test"
SEED = "ab712ad69293f5586c8d67a566011c884ffc8944"
REFERENCE = "00c8245d3f6d2e837a659a028908aa586022dbd1"
SCOPES = (".github/workflows/ci.yml=_local_root",
          ".github/workflows/scenario.yml=fixtures/minimal")
# Independently observed from the actual MAIN CI runner log.
STAGES = [
    ("reference-selection", 0.46325385599999436),
    ("snapshot-installation", 0.44261296599999866),
    ("multi-root-and-projects", 0.9450908620000007),
    ("scenario-verification", 0.7830588829999954),
    ("scenario-suite", 0.5544544260000066),
    ("run-evidence", 44.12968393499999),
    ("integrated-snapshot", 5.032214531000022),
]


class PhaseReportAcceptance(unittest.TestCase):
    def test_actual_archived_phases_and_legacy_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "archive.git"
            subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "fetch", "--no-tags",
                            f"https://github.com/{REPO}.git", SEED], check=True)
            subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/log", SEED],
                           check=True)
            archive = LocalArchive(repo, scopes=SCOPES)

            def read(run):
                client = GitHub(REPO, os.environ["GH_TOKEN"])
                return phase_report(archive, client, REPO, 1491288517, run, 1)

            started = perf_counter()
            with ThreadPoolExecutor(max_workers=2) as pool:
                own, fixture = pool.map(read, (48629386087, 48629440292))
            print(f"LOG phase reports: {perf_counter() - started:.3f} s")
            for row, scope, wall, job, artifact_id in (
                    (own, "_local_root", 99, 96, 16445893915),
                    (fixture, "fixtures/minimal", 13, 10, 16447235960)):
                self.assertEqual(SEED, row["archive_commit"])
                self.assertEqual(scope, row["scope"])
                self.assertEqual("producer-reported", row["availability"])
                self.assertEqual(artifact_id, row["reference"]["artifact_id"])
                self.assertEqual("success", row["observed_timing"]["conclusion"])
                self.assertEqual(wall, row["observed_timing"]["wall_proxy_seconds"])
                self.assertEqual(job, row["observed_timing"]["job_elapsed_sum_seconds"])
                self.assertEqual(1, row["observed_timing"]["job_count"])
                self.assertEqual(REFERENCE, row["producer_timing"]["reference_sha"])
                self.assertEqual("producer-reported-not-independent-verification",
                                 row["producer_timing"]["trust"])
                self.assertIn("runner-setup-time", row["not_measured"])
                self.assertIn("LOG-collection-duration", row["not_measured"])
            self.assertEqual("37a7c57b7b7677fb5e2daa0ca032f636e578f68a",
                             own["producer_timing"]["source_sha"])
            self.assertAlmostEqual(52.356081522, own["producer_timing"]["elapsed_seconds"], places=8)
            self.assertEqual(STAGES, [(s["name"], s["elapsed_seconds"])
                                      for s in own["producer_timing"]["stages"]])
            self.assertTrue(all(s["status"] == "passed" for s in own["producer_timing"]["stages"]))
            self.assertEqual("0f927c0e7aa9ef5317811d8fdeb1f759694e760d",
                             fixture["producer_timing"]["source_sha"])
            self.assertAlmostEqual(0.149, fixture["producer_timing"]["elapsed_seconds"], places=3)

            # Independently inspect the exact artifact bytes for the fixture
            # phase values, not the phase report's decoded representation.
            client = GitHub(REPO, os.environ["GH_TOKEN"])
            run = client.attempt(48629440292, 1)
            item, = [a for a in client.artifacts(run) if a["id"] == 16447235960]
            raw = client.download_receipt(item)
            self.assertEqual("sha256:" + hashlib.sha256(raw).hexdigest(),
                             fixture["reference"]["digest"])
            with ZipFile(io.BytesIO(raw)) as zipped:
                suite = json.loads(zipped.read("suite.json"))
            self.assertEqual(suite, {k: v for k, v in fixture["producer_timing"].items()
                                     if k != "trust"})
            scenario, = suite["scenarios"]
            self.assertEqual(("success", "success", 1, 1),
                             tuple(scenario[k] for k in ("scenario", "actual_conclusion",
                                                        "tasks", "selected_tasks")))
            self.assertLessEqual(sum(scenario[k] for k in
                ("plan_seconds", "execution_seconds", "verification_seconds")), suite["elapsed_seconds"])
            legacy = read(48610640328)
            self.assertEqual("not-recorded", legacy["availability"])
            self.assertIsNone(legacy["producer_timing"])
            self.assertEqual(SEED, archive.head())
            print("Own CI phase evidence:", json.dumps(own, sort_keys=True))
            print("Minimal phase evidence:", json.dumps(fixture, sort_keys=True))
