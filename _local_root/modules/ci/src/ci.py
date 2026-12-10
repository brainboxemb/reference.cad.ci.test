"""Execute independent acceptance checks on one runner.

The snapshot installer requires distinct consumer roots for distinct selections.
Use one disposable local worktree for policy installation, not another runner or
reference checkout. All other checks share the fixture and resolved reference.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter

from reference import record, install_fixture_roots


ROOT = Path.cwd()
REFERENCE = ROOT / "reference"
VERSION = "0.0.0"
RELEASE = REFERENCE / "modules/release/src"


def invoke(*args, cwd=ROOT, pythonpath=(), **variables):
    env = dict(os.environ, **variables)
    if pythonpath:
        env["PYTHONPATH"] = os.pathsep.join(str(cwd / p) for p in pythonpath)
    else:
        env.pop("PYTHONPATH", None)
    print("+", *args, flush=True)
    subprocess.run(args, cwd=cwd, env=env, check=True)


def python(*args, **kwargs):
    invoke(sys.executable, *args, **kwargs)


def tests(pattern, *, directory="_local_root/modules/ci/tests", **kwargs):
    python("-m", "unittest", "discover", "-s", directory, "-p", pattern, "-v", **kwargs)


def snapshot(selection, archive, destination, revision):
    selection = destination / selection if not selection.is_absolute() else selection
    python("-m", "cad_reference_release", "assemble", "--repository", str(REFERENCE),
           "--source-sha", revision, "--version", VERSION, "--selection", str(selection),
           "--output", str(archive), pythonpath=(RELEASE,))
    python("-m", "cad_reference_release", "install", "--archive", str(archive),
           "--source-sha", revision, "--version", VERSION, "--root", str(destination),
           "--selection", str(selection), pythonpath=(RELEASE,))


def policy_checks(revision, branch):
    with tempfile.TemporaryDirectory(prefix="ci-policy-") as tmp:
        fixture = Path(tmp) / "fixture"
        invoke("git", "worktree", "add", "--detach", str(fixture), "HEAD")
        try:
            # The pin check reads the shared checkout through an explicit path.
            tests("test_pin.py", CANDIDATE_SHA=revision, CANDIDATE_VERSION=VERSION,
                  REFERENCE_BRANCH=branch)
            archive = ROOT / "reference-candidate.zip"
            snapshot(Path("_local_root/modules/ci/data/selection.json"), archive, fixture, revision)
            tests("test_installation.py", cwd=fixture,
                  pythonpath=("modules/release/src",), SNAPSHOT=str(archive),
                  CANDIDATE_SHA=revision, CANDIDATE_VERSION=VERSION)
            tests("test_reference_policy.py", cwd=fixture, directory="_local_root/modules/ci/tests",
                  pythonpath=("modules/merge-policy/src", "modules/branch-cleanup/src"))
        finally:
            invoke("git", "worktree", "remove", "--force", str(fixture))


def project_checks(revision):
    snapshot(Path("_local_root/modules/ci/data/ci-selection.json"), ROOT / "ci-candidate.zip", ROOT, revision)
    paths = ("modules/ci/src",)
    tests("test_multi_root.py", pythonpath=paths)
    tests("test_catalog_fixture.py", directory="fixtures/cad/test/verification")
    plan = ROOT / "log-producer/host-plan.json"
    python("-m", "cad_reference_ci.project_checks", "plan", "--evidence", str(plan),
           pythonpath=paths)
    tests("test_host_plan.py", pythonpath=paths)
    projects = json.loads(plan.read_text())["plan"]["include"]
    # Preserve the existing isolated-output assertion for every project.
    # Move verified output aside until the next project has run.
    failures = []
    with tempfile.TemporaryDirectory(prefix="ci-project-evidence-") as tmp:
        saved = Path(tmp)
        try:
            for row in projects:
                project = row["project"]
                output = ROOT / "build/test"
                try:
                    python("-m", "cad_reference_ci.project_checks", "run",
                           "--scope", "test", "--project", project, pythonpath=paths)
                    tests("test_project_evidence.py", PROJECT_ID=project)
                except subprocess.CalledProcessError:
                    failures.append(project)
                finally:
                    if output.exists():
                        shutil.move(str(output), str(saved / project))
        finally:
            for row in projects:
                project = row["project"]
                staged = saved / project
                if staged.exists():
                    output = ROOT / "build/test"
                    output.mkdir(parents=True, exist_ok=True)
                    # Preserve unexpected paths too; do not silently overwrite evidence.
                    for child in staged.iterdir():
                        target = output / child.name
                        if target.exists():
                            target = output / ("unexpected-" + project + "-" + child.name)
                        shutil.move(str(child), str(target))
    if failures:
        raise RuntimeError("Project checks failed: " + ", ".join(failures))


def integrated_checks(revision):
    destination = ROOT / "copied-reference"
    destination.mkdir()
    snapshot(REFERENCE / "distribution/selection.json",
             ROOT / "integrated-candidate.zip", destination, revision)
    tests("test_integrated_snapshot.py",
          pythonpath=("copied-reference/modules/ci/src", "copied-reference/modules/release/src"),
          INTEGRATED_SHA=revision, INTEGRATED_VERSION=VERSION)
    invoke("hugo", "--source", "copied-reference/site", "--destination",
           str(ROOT / "copied-site"), "--baseURL",
           "https://brainboxemb.github.io/reference.cad.ci/test/", HUGO_PARAMS_CADSCOPE="test")
    tests("test*.py", directory="copied-reference/modules/pages/tests",
          CAD_SCOPE="test", CAD_SITE="copied-site")


def main():
    started = perf_counter()
    branch = os.environ["REFERENCE_BRANCH"]
    revision = record(branch, REFERENCE, ROOT / "log-producer/reference-target.json")
    observed = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if observed != os.environ["EXPECTED_SOURCE_SHA"]:
        raise RuntimeError("Acceptance checkout differs from requested source")
    def scenario_checks():
        started = perf_counter()
        install_fixture_roots(REFERENCE, ("minimal", "lib", "cad", "tool"))
        print(f"Fixture reference installation (four roots): {perf_counter() - started:.3f} s", flush=True)
        tests("test_scenarios.py", directory="fixtures/minimal/test/verification",
              pythonpath=("fixtures/minimal/root/modules/ci/src",))

    tests("test_*workflow.py")
    stages = [
        ("reference-selection", lambda: tests("test_reference_selection.py", directory="_local_root/modules/ci/tests")),
        ("snapshot-installation", lambda: policy_checks(revision, branch)),
        ("multi-root-and-projects", lambda: project_checks(revision)),
        ("scenario-verification", scenario_checks),
        ("scenario-suite", lambda: python("fixtures/minimal/test/scenario.py", "--scenario", "baseline",
                                          "suite", "--reference", str(REFERENCE), "--branch", branch,
                                          "--output", "scenario-output",
                                          pythonpath=("fixtures/minimal/root/modules/ci/src", "_local_root/modules/ci/src"))),
        ("run-evidence", lambda: tests("test_current_log.py",
                                      directory="_local_root/modules/run-evidence/tests",
                                      pythonpath=("fixtures/minimal/root/modules/run-evidence/src",))),
        ("integrated-snapshot", lambda: integrated_checks(revision)),
    ]
    results = []
    for name, run in stages:
        begin = perf_counter()
        status = "passed"
        try:
            run()
        except Exception as error:
            status = "failed"
            print(f"{name}: {error}", file=sys.stderr, flush=True)
        results.append({"name": name, "status": status, "elapsed_seconds": perf_counter() - begin})
    timing = {"schema": 1, "source_sha": observed, "reference_sha": revision,
              "elapsed_seconds": perf_counter() - started, "stages": results}
    (ROOT / "log-producer/acceptance-timing.json").write_text(json.dumps(timing, indent=2) + "\n")
    print(json.dumps(timing, indent=2), flush=True)
    return int(any(row["status"] != "passed" for row in results))


if __name__ == "__main__":
    sys.exit(main())
