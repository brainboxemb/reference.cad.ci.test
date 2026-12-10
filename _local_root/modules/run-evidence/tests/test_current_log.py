"""Collect the current Scenario results using controlled GitHub responses."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock
from zipfile import ZIP_DEFLATED, ZipFile

from cad_reference_run_evidence.publish import collect_projections, append_metadata
from cad_reference_run_evidence.archive import LocalArchive
from cad_reference_run_evidence.record import EvidenceError


class CurrentLogTests(unittest.TestCase):
    def test_current_scenario_results_and_public_record(self):
        suite = Path("scenario-output")
        summary = json.loads((suite / "suite.json").read_text())
        self.assertEqual("baseline", summary["selection"])
        repository = "example/fixture"
        source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(source, summary["source_sha"])
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for file in sorted(suite.rglob("*.json")):
                archive.write(file, file.relative_to(suite).as_posix())
        raw = buffer.getvalue()
        start = "2026-01-01T12:00:00Z"
        end = "2026-01-01T12:00:02Z"
        run = {"id": 123, "run_attempt": 1,
               "repository": {"id": 42, "full_name": repository},
               "head_repository": {"id": 42}, "head_sha": source, "head_branch": "main",
               "path": ".github/workflows/scenario.yml", "event": "workflow_dispatch",
               "status": "completed", "conclusion": "success", "created_at": start,
               "run_started_at": start, "updated_at": end, "pull_requests": []}
        artifact = {"id": 456, "name": "scenario-suite-123-a1", "expired": False,
                    "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                    "size_in_bytes": len(raw), "created_at": end,
                    "expires_at": "2027-01-01T12:00:02Z",
                    "workflow_run": {"id": 123, "repository_id": 42,
                                     "head_repository_id": 42, "head_sha": source,
                                     "head_branch": "main"}}
        client = Mock()
        client.attempt.return_value = run
        client.jobs.return_value = [{"id": 12, "run_id": 123, "run_attempt": 1,
                                    "status": "completed", "conclusion": "success",
                                    "created_at": start, "started_at": start, "completed_at": end}]
        client.artifacts.return_value = [artifact]
        client.download_receipt.return_value = raw
        public, diagnostics = collect_projections(client, repository, 123, 1,
                                                  collect_job=True, collect_reference=True)
        client.attempt.assert_called_once_with(123, 1)
        client.jobs.assert_called_once_with(123, 1)
        client.artifacts.assert_called_once_with(run)
        client.download_receipt.assert_called_once_with(artifact)
        manifest = public["manifest.json"]
        self.assertEqual((42, 123, 1, source, "success"),
                         tuple(manifest[k] for k in ("repository_id", "run_id", "attempt",
                                                    "head_sha", "conclusion")))
        self.assertEqual("github-observed-metadata-only", manifest["publication_profile"])
        self.assertIsNone(public["results.json"]["producer_results"])
        self.assertEqual("producer-reported", diagnostics["manifest.json"]["job_plan"]["availability"])
        cases = diagnostics["results.json"]["producer_results"]["scenarios"]
        expected = {"success": ["success"], "failure": ["failure"],
                    "skipped": ["success", "skipped"], "parallel": ["success", "failure", "success"]}
        self.assertEqual(expected, {case["scenario"]: [t["status"] for t in case["tasks"]]
                                    for case in cases})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "log.git"
            subprocess.run(["git", "init", "--bare", "-q", str(root)], check=True)
            archive = LocalArchive(root, scopes=((".github/workflows/scenario.yml=fixtures/minimal"),))
            with self.assertRaises(EvidenceError):
                append_metadata(archive, diagnostics, summary["reference_sha"])
            first = append_metadata(archive, public, summary["reference_sha"])
            head = archive.head()
            self.assertEqual("appended", first["status"])
            self.assertEqual("unchanged", append_metadata(archive, public, summary["reference_sha"])["status"])
            self.assertEqual(head, archive.head())
            def read(path):
                return json.loads(subprocess.check_output(
                    ["git", "-C", str(root), "show", head + ":" + path]))
            index = read("index.json")
            entry = index["runs"]["42/123/1"]
            self.assertTrue(entry["path"].startswith("fixtures/minimal/runs/"))
            self.assertEqual(manifest["conclusion"], read(entry["path"] + "/manifest.json")["conclusion"])
            self.assertIsNone(read(entry["path"] + "/results.json")["producer_results"])
