"""Run independent evidence checks using the existing collector entrypoints.

All fixtures share one checkout, Python environment and runner. The collector
owns artifact validation; this test driver owns historical fixture selection.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter


def main():
    root = Path.cwd()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "reference/modules/run-evidence/src")
    repository = env["GITHUB_REPOSITORY"]
    revision = env["COLLECTOR_SHA"]

    def invoke(module, *args):
        subprocess.run([sys.executable, "-m", module, *args], env=env, check=True)

    def collect(run, output, *options, public=False):
        module = "cad_reference_run_evidence"
        if public:
            module += ".publish"
        invoke(module, "--repository", repository, "--run-id", str(run), "--attempt", "1",
               "--collector-revision", revision, "--output", output, *options)

    invoke("cad_reference_run_evidence.capture", "--config", "ci.yml",
           "--output", "log-producer/receipt.json")
    # Each worker owns a distinct output directory. The two raw-log
    # observations share one directory and remain ordered within one worker.
    def raw_logs():
        collect(48561022293, "log", "--observe-logs")
        collect(48565843920, "log", "--observe-logs")

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(raw_logs),
            pool.submit(collect, 48567098093, "log-receipt", "--collect-receipt"),
            pool.submit(collect, 48569491099, "log-plan", "--collect-receipt", "--collect-host-plan"),
            pool.submit(collect, 48569491099, "log-public", public=True),
            pool.submit(collect, 48595667938, "scenario-log", "--collect-job", public=True),
            pool.submit(collect, 48596796629, "scenario-log-failure", "--collect-job", public=True),
            pool.submit(collect, 48598925587, "scenario-log-baseline", "--collect-job", public=True),
        ]
        for future in futures:
            future.result()
    print(f"Historical collectors: 8 invocations, at most 4 workers, {perf_counter() - started:.3f} s",
          flush=True)
    for pattern in ("test_run_evidence.py", "test_log_archive.py",
                    "test_log_publication.py", "test_scoped_log.py", "test_log_health.py",
                    "test_phase_report.py"):
        invoke("unittest", "discover", "-s", "_local_root/modules/run-evidence/tests", "-p", pattern, "-v")
    invoke("unittest", "discover", "-s", "fixtures/minimal/test/verification",
           "-p", "test_scenario_evidence.py", "-v")
    invoke("unittest", "discover", "-s", "fixtures/minimal/test/verification",
           "-p", "test_completed_scenario_log.py", "-v")
    invoke("unittest", "discover", "-s", "_local_root/modules/ci/tests", "-p", "test_*workflow.py", "-v")


if __name__ == "__main__":
    main()
