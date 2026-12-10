"""Verify actual completed-run delivery and public-only archive publication."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.publish import RemoteArchive, append_metadata, collect_projections
from cad_reference_run_evidence.receipt import MAX_ARCHIVE


REPO = "brainboxemb/reference.cad.ci.test"
COLLECTOR = "0053545d9536c62bce3da9fa986749ededc67331"
# Actual isolated push-probe runs and automatic MAIN LOG deliveries.
# (run, attempt, outcome, producer SHA, suite artifact, LOG run, LOG artifact)
CASES = (
    (48608228419, 1, "success", "15f52a11137601a30c43fb4b2d1dfbd681c735bf",
     16435516652, 48608283638, 16434408880),
    (48608471625, 1, "failure", "366a5abe95957eb384f648cbbd86f21f9ed6fdaa",
     16433739037, 48608533164, 16435901219),
    (48608471625, 2, "failure", "366a5abe95957eb384f648cbbd86f21f9ed6fdaa",
     16434022947, 48608686135, 16435552186),
    (48608662348, 1, "cancelled", "09aa85fe0f9fc77000aad81aaa33e7db3e9fb499",
     16435860607, 48608814003, 16434632019),
    (48608743703, 1, "success", "fb7e68043b66565547657f6dc1969c1ca9e8e7af",
     16435921476, 48608855044, 16434063734),
)

# Independent expected GitHub artifact metadata (not producer JSON).
REFERENCES = {
    16435516652: ("f7a9dd517e257439625b83a4e82bd90ebd59bba29d64f1df6430e5db0b2d7ea3", 1725,
                  "2026-12-10T17:46:38Z", "2027-03-10T17:46:29Z"),
    16433739037: ("51c96d4eb718bc5d73cbe643b22f5ba714bb0ed264086a8514d2cef4a70e9c4d", 1722,
                  "2026-12-10T17:47:53Z", "2027-03-10T17:47:43Z"),
    16434022947: ("9ae426edfe02f87d244e64028f886968364ce8614eef02151b80cc1c44854711", 1720,
                  "2026-12-10T17:48:39Z", "2027-03-10T17:48:28Z"),
    16435860607: ("4eb60480a688c7729f21736bdbb062898690172d8e448104dbcb450971dc295f", 938,
                  "2026-12-10T17:49:20Z", "2027-03-10T17:48:41Z"),
    16435921476: ("a3c093a0348069c2989bf161dd13cee4470787f2886fbd65c381e627de115101", 1723,
                  "2026-12-10T17:49:32Z", "2027-03-10T17:49:06Z"),
}


def expected_reference(artifact_id):
    digest, size, created, expires = REFERENCES[artifact_id]
    return {"kind": "scenario-suite", "availability": "available",
            "basis": "github-api-run-link-name-and-creation-window",
            "content_verified": False, "artifact_id": artifact_id,
            "digest": "sha256:" + digest, "size_in_bytes": size,
            "created_at": created, "expires_at": expires}


class CompletedScenarioLogTests(unittest.TestCase):
    def read_delivery(self, client, run_id, attempt, log_run, log_artifact):
        run = client.attempt(log_run, 1)
        self.assertEqual((log_run, 1, "workflow_run", "completed", "success"),
                         tuple(run[k] for k in ("id", "run_attempt", "event", "status", "conclusion")))
        self.assertEqual(".github/workflows/log.yml", run["path"])
        matches = [a for a in client.artifacts(run)
                   if a["name"] == f"log-{run_id}-a{attempt}"]
        self.assertEqual(1, len(matches))
        artifact = matches[0]
        self.assertEqual(log_artifact, artifact["id"])
        raw = client.download_receipt(artifact)
        self.assertLessEqual(len(raw), MAX_ARCHIVE)
        self.assertEqual("sha256:" + hashlib.sha256(raw).hexdigest(), artifact["digest"])
        with ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            self.assertLessEqual(len(members), 10)
            self.assertLessEqual(sum(m.file_size for m in members), MAX_ARCHIVE)
            paths = [m.filename for m in members]
            manifest_path, = [name for name in paths if name.endswith("/manifest.json")]
            prefix = manifest_path.removesuffix("manifest.json")
            manifest = json.loads(archive.read(manifest_path))
            self.assertEqual(prefix, manifest["display_name"] + "/")
            expected = {prefix + row["path"] for row in manifest["files"]} | {manifest_path}
            self.assertEqual(len(expected), len(paths))
            self.assertEqual(expected, set(paths))
            records = {"manifest.json": manifest}
            for row in manifest["files"]:
                data = archive.read(prefix + row["path"])
                self.assertEqual(row["size"], len(data))
                self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest())
                if row["path"].endswith(".json"):
                    records[row["path"]] = json.loads(data)
            return records

    def check_attempt(self, case):
        run_id, attempt, outcome, source, suite_artifact, log_run, log_artifact = case
        client = GitHub(REPO, os.environ["GH_TOKEN"])
        delivered = self.read_delivery(client, run_id, attempt, log_run, log_artifact)
        manifest = delivered["manifest.json"]
        self.assertEqual((run_id, attempt, outcome, source, COLLECTOR),
                         tuple(manifest[k] for k in ("run_id", "attempt", "conclusion",
                                                     "head_sha", "collector_revision")))
        self.assertEqual("read-only-job-diagnostics", manifest["publication_profile"])
        self.assertEqual("push", manifest["event"])
        self.assertEqual(1, delivered["timing.json"]["jobs_total_observed"])
        self.assertEqual(outcome, delivered["results.json"]["github_conclusion"])
        metadata, diagnostics = collect_projections(client, REPO, run_id, attempt,
                                                    collect_job=True, collect_reference=True)
        reference = expected_reference(suite_artifact)
        self.assertEqual(reference, metadata["manifest.json"]["diagnostic_artifact"])
        self.assertEqual(reference, diagnostics["manifest.json"]["diagnostic_artifact"])
        self.assertNotIn("diagnostic_artifact", manifest)
        self.assertEqual(outcome, metadata["manifest.json"]["conclusion"])
        self.assertEqual("github-observed-metadata-only", metadata["manifest.json"]["publication_profile"])
        self.assertNotIn("job_plan", metadata["manifest.json"])
        self.assertIsNone(metadata["results.json"]["producer_results"])
        self.assertEqual("not-collected", metadata["plan.json"]["availability"])
        self.assertNotIn("suite", metadata["timing.json"])
        if outcome == "cancelled":
            self.assertIn(manifest["job_plan"]["availability"],
                          ("missing", "rejected-or-unavailable"))
            self.assertIsNone(delivered["results.json"]["producer_results"])
            self.assertIsNone(diagnostics["results.json"]["producer_results"])
        else:
            self.assertEqual("producer-reported", manifest["job_plan"]["availability"])
            self.assertEqual(suite_artifact, manifest["job_plan"]["artifact_id"])
            plan, = delivered["plan.json"]["jobs"]
            self.assertEqual(("minimal", outcome, source),
                             (plan["project"], plan["id"], plan["source_sha"]))
            self.assertEqual("fixtures/minimal/root", plan["owner"]["root"])
            self.assertEqual("local", plan["execution"]["scheduler"])
            self.assertEqual(1, len(plan["tasks"]))
            suite = delivered["timing.json"]["suite"]
            self.assertEqual(outcome, suite["selection"])
            self.assertEqual(COLLECTOR, suite["reference_sha"])
            scenario, = delivered["results.json"]["producer_results"]["scenarios"]
            task, = scenario["tasks"]
            self.assertEqual(outcome, task["status"])
            self.assertEqual(plan["plan_sha256"], task["plan_sha256"])
            self.assertEqual(outcome == "success", task["exit_code"] == 0)
            self.assertEqual(delivered["plan.json"]["jobs"], diagnostics["plan.json"]["jobs"])
            self.assertEqual(suite, diagnostics["timing.json"]["suite"])
            self.assertEqual(delivered["results.json"]["producer_results"],
                             diagnostics["results.json"]["producer_results"])
        return metadata

    def test_completed_attempts_and_competing_public_appends(self):
        # All checks use one runner. Independent read-only API requests overlap
        # locally; no extra runner or new scenario execution is required.
        with ThreadPoolExecutor(max_workers=4) as pool:
            projections = list(pool.map(self.check_attempt, CASES))
        revision = os.environ["COLLECTOR_SHA"]
        with tempfile.TemporaryDirectory() as tmp:
            remote = Path(tmp) / "archive.git"
            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
            publisher = RemoteArchive(str(remote))
            for metadata in projections[:3]:
                self.assertEqual("appended", append_metadata(publisher, metadata, revision)["status"])
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda row: append_metadata(publisher, row, revision),
                                        projections[3:]))
            self.assertEqual(["appended", "appended"], [r["status"] for r in results])
            for metadata in projections:
                self.assertEqual("unchanged", append_metadata(publisher, metadata, revision)["status"])

            def read(path):
                return subprocess.check_output(["git", "-C", str(remote), "show",
                                                "refs/heads/log:" + path])

            index = json.loads(read("index.json"))
            self.assertEqual({f"1491288517/{r}/{a}" for r, a, *_ in CASES}, set(index["runs"]))
            for run_id, attempt, outcome, _, suite_artifact, *_ in CASES:
                entry = index["runs"][f"1491288517/{run_id}/{attempt}"]
                prefix = entry["path"] + "/"
                raw_manifest = read(prefix + "manifest.json")
                manifest = json.loads(raw_manifest)
                self.assertEqual(entry["manifest_sha256"], hashlib.sha256(raw_manifest).hexdigest())
                self.assertEqual(outcome, manifest["conclusion"])
                self.assertEqual("github-observed-metadata-only", manifest["publication_profile"])
                self.assertNotIn("job_plan", manifest)
                self.assertEqual(expected_reference(suite_artifact), manifest["diagnostic_artifact"])
                self.assertIsNone(manifest["head_ref"])
                self.assertEqual("not-collected", json.loads(read(prefix + "plan.json"))["availability"])
                self.assertIsNone(json.loads(read(prefix + "results.json"))["producer_results"])
                self.assertNotIn("suite", json.loads(read(prefix + "timing.json")))
