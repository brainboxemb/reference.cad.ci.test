"""Independent test scenario selection and verification, not the Job runner."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

import yaml


def load(root, scenario):
    if scenario not in {"success", "failure", "skipped", "parallel", "cancel"}:
        raise ValueError("unknown scenario")
    path = root / "fixtures/minimal/test/scenarios" / (scenario + ".yml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if set(data) != {"schema", "id", "job", "expected"} or data["schema"] != 1 or data["id"] != scenario:
        raise ValueError("invalid scenario identity")
    tasks = data["job"]["tasks"]
    expected = data["expected"]
    if set(expected) != {"conclusion", "tasks"} or set(expected["tasks"]) != {t["id"] for t in tasks}:
        raise ValueError("scenario expectations do not cover every task")
    return data


def prepare(root, scenario, output):
    data = load(root, scenario)
    output.mkdir(parents=True, exist_ok=True)
    (output / "request.json").write_text(json.dumps(data["job"]["tasks"], indent=2) + "\n")


def verify(root, scenario, plan_path, result_dir):
    data = load(root, scenario)
    plan = json.loads(plan_path.read_text())
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if plan["source_sha"] != sha or plan["project"] != "minimal" or plan["id"] != scenario:
        raise AssertionError("incorrect Job identity")
    if plan["owner"] != {"root": ".", "source": "src", "tests": "tests"}:
        raise AssertionError("Job did not use standalone consumer paths")
    core = {k: v for k, v in plan.items() if k != "plan_sha256"}
    digest = hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if plan["plan_sha256"] != digest:
        raise AssertionError("incorrect Job digest")
    expected = data["expected"]["tasks"]
    requested = data["job"]["tasks"]
    if [{k: row[k] for k in ("id", "task", "selected")} for row in plan["tasks"]] != requested:
        raise AssertionError("incorrect resolved task selection")
    receipts = {}
    for file in sorted(result_dir.rglob("task-result.json")):
        row = json.loads(file.read_text())
        ident = row["task_id"]
        if ident in receipts or ident not in expected:
            raise AssertionError("duplicate or unknown task receipt")
        if (row["source_sha"], row["plan_sha256"], row["job_id"], row["project"]) != (
                sha, digest, scenario, "minimal"):
            raise AssertionError("task receipt identity mismatch")
        if row["status"] != expected[ident] or row["elapsed_seconds"] < 0:
            raise AssertionError("unexpected task result")
        if (row["exit_code"] == 0) != (row["status"] in {"success", "skipped"}):
            raise AssertionError("exit status mismatch")
        receipts[ident] = row["status"]
    if scenario == "cancel":
        raise AssertionError("cancellation requires independent completed-run verification")
    if receipts != expected:
        raise AssertionError(f"missing task results: {set(expected) - set(receipts)}")
    actual = "failure" if "failure" in receipts.values() else "success"
    if actual != data["expected"]["conclusion"]:
        raise AssertionError("unexpected expected workflow outcome")
    print(f"Scenario {scenario}: verified {len(receipts)} task results; expected run {actual}")


def suite(root, output, reference, branch, selection):
    """Run all finite baseline scenarios together; retain actual task outcomes."""
    from cad_reference_ci.jobs import resolve, execute_job, write_new
    from reference import record

    root = root.resolve()
    consumer = root / "fixtures/minimal/root"
    import cad_reference_ci.jobs as installed
    if not Path(installed.__file__).resolve().is_relative_to(consumer / "modules/ci/src"):
        raise RuntimeError("Scenario must execute the installed consumer copy")
    start = perf_counter()
    if output.exists():
        raise ValueError("suite output already exists")
    output.mkdir(parents=True)
    reference_sha = record(branch, reference, output / "reference-target.json")
    state = json.loads((consumer / ".reference/installed.json").read_text())
    if state["source_sha"] != reference_sha:
        raise RuntimeError("installed consumer reference revision differs")
    names = ("success", "failure", "skipped", "parallel") if selection == "baseline" else (selection,)
    summary = []
    for name in names:
        data = load(root, name)
        folder = output / name
        folder.mkdir()
        t = perf_counter()
        job = resolve(consumer, "minimal", name, data["job"]["tasks"],
                      scheduler="local-parallel" if name == "parallel" else "local")
        write_new(folder / "job.json", job)
        plan_seconds = perf_counter() - t
        result = execute_job(consumer, job, folder / "results")
        if name == "cancel":
            # A normal completion is not a successful cancellation test.
            raise AssertionError("cancel scenario completed without cancellation")
        t = perf_counter()
        verify(root, name, folder / "job.json", folder / "results")
        verification_seconds = perf_counter() - t
        if result["conclusion"] != data["expected"]["conclusion"]:
            raise AssertionError("scenario outcome mismatch")
        summary.append({"scenario": name, "actual_conclusion": result["conclusion"],
                        "expected_conclusion": data["expected"]["conclusion"],
                        "plan_seconds": plan_seconds, "execution_seconds": result["elapsed_seconds"],
                        "verification_seconds": verification_seconds,
                        "tasks": len(job["tasks"]),
                        "selected_tasks": sum(t["selected"] for t in job["tasks"])})
    total = perf_counter() - start
    write_new(output / "suite.json", {
        "schema": 1, "kind": "scenario-suite", "selection": selection,
        "reference_sha": reference_sha, "source_sha": subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip(),
        "elapsed_seconds": total, "scenarios": summary})
    print(f"Suite {selection}: {len(summary)} scenarios, "
          f"{sum(r['tasks'] for r in summary)} tasks, {total:.3f} s")
    # The baseline is an acceptance suite; expected failures remain visible in
    # the actual task/scenario results. A single deliberately failing manual
    # scenario still propagates its actual failure to GitHub.
    return int(selection != "baseline" and summary[0]["actual_conclusion"] == "failure")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scenario", default="baseline")
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--plan", type=Path, required=True)
    check.add_argument("--results", type=Path, required=True)
    batch = sub.add_parser("suite")
    batch.add_argument("--output", type=Path, required=True)
    batch.add_argument("--reference", type=Path, required=True)
    batch.add_argument("--branch", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.root, args.scenario, args.output)
    elif args.command == "verify":
        verify(args.root, args.scenario, args.plan, args.results)
    else:
        raise SystemExit(suite(args.root, args.output, args.reference, args.branch, args.scenario))
