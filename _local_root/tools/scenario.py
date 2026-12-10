"""Independent test scenario selection and verification, not the Job runner."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import yaml


def load(root, scenario):
    if scenario not in {"success", "failure", "skipped", "parallel", "cancel"}:
        raise ValueError("unknown scenario")
    path = root / "roots/minimal/scenarios" / (scenario + ".yml")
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scenario", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--plan", type=Path, required=True)
    check.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.root, args.scenario, args.output)
    else:
        verify(args.root, args.scenario, args.plan, args.results)
