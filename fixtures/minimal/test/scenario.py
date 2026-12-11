"""Independent test scenario selection and verification, not the Job runner."""
import argparse
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch
from time import perf_counter

import yaml


def load(root, scenario):
    if scenario not in {"success", "failure", "skipped", "parallel", "cancel", "sequence", "process_error"}:
        raise ValueError("unknown scenario")
    path = root / "fixtures/minimal/test/scenarios" / (scenario + ".yml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    fields = {"schema", "id", "job", "expected"}
    if (not isinstance(data, dict) or set(data) not in (fields | {"root"}, fields | {"mock"})
            or data["schema"] != 1 or data["id"] != scenario):
        raise ValueError("invalid scenario identity")
    job = data["job"]
    if (not isinstance(job, dict) or set(job) != {"action", "scheduler", "tasks"}
            or job["action"] != "test" or job["scheduler"] not in ("local", "local-parallel")):
        raise ValueError("unsupported scenario Job action or scheduler")
    tasks = job["tasks"]
    if (not isinstance(tasks, list) or not tasks
            or any(not isinstance(t, dict) or set(t) != {"id", "task", "selected"}
                   or t["task"] not in ("consumer", "secondary") or type(t["selected"]) is not bool
                   or not isinstance(t["id"], str) for t in tasks)
            or len({t["id"] for t in tasks}) != len(tasks)):
        raise ValueError("invalid scenario task request")
    expected = data["expected"]
    fields = {"conclusion", "tasks"}
    if "mock" in data:
        if job["scheduler"] != "local":
            raise ValueError("ordered mock responses require a sequential scheduler")
        mock = data["mock"]
        if not isinstance(mock, dict) or set(mock) != {"test.execute"}:
            raise ValueError("unsupported mock dependency")
        definition = mock["test.execute"]
        if not isinstance(definition, dict) or set(definition) != {"side_effect"}:
            raise ValueError("invalid mock definition")
        effects = definition["side_effect"]
        if (not isinstance(effects, list) or not effects or len(effects) > 16
                or any(not isinstance(effect, dict) or not (
                           (set(effect) == {"return"} and type(effect["return"]) is int
                            and 0 <= effect["return"] <= 255)
                           or effect == {"raise": "FileNotFoundError"})
                       for effect in effects)):
            raise ValueError("mock responses must contain an exit code or FileNotFoundError")
        fields.add("calls")
        if (not isinstance(expected, dict) or expected.get("calls") != {"test.execute": len(effects)}
                or type(expected["calls"]["test.execute"]) is not int):
            raise ValueError("expected call count must cover the mock responses")
    else:
        root_behavior = data["root"]
        if not isinstance(root_behavior, dict) or set(root_behavior) != {"behaviour"}:
            raise ValueError("invalid scenario root behavior")
        behaviour = root_behavior["behaviour"]
        if not isinstance(behaviour, dict) or set(behaviour) != {t["task"] for t in tasks}:
            raise ValueError("root behavior must cover exactly the requested operations")
        for value in behaviour.values():
            if (not isinstance(value, dict) or set(value) != {"exit_code", "delay_seconds"}
                    or type(value["exit_code"]) is not int or value["exit_code"] not in (0, 1)
                    or type(value["delay_seconds"]) is not int or not 0 <= value["delay_seconds"] <= 90):
                raise ValueError("invalid mocked exit code or delay")
    if (not isinstance(expected, dict) or set(expected) != fields
            or set(expected["tasks"]) != {t["id"] for t in tasks}):
        raise ValueError("scenario expectations do not cover every task")
    return data


@contextmanager
def root_behaviour(data):
    """Pass only input behavior to the consumer through its process environment.

    Scenarios run sequentially; tasks within a Job may run concurrently.
    Expected results never enter the consumer environment or Job runner.
    """
    key = "MINIMAL_ROOT_BEHAVIOUR"
    previous = os.environ.get(key)
    os.environ[key] = json.dumps(data["root"]["behaviour"], sort_keys=True)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous


def prepare(root, scenario, output):
    data = load(root, scenario)
    output.mkdir(parents=True, exist_ok=True)
    (output / "request.json").write_text(json.dumps(data["job"]["tasks"], indent=2) + "\n")
    if "root" in data:
        (output / "root-behaviour.json").write_text(json.dumps(data["root"]["behaviour"], indent=2) + "\n")
    else:
        (output / "mock.json").write_text(json.dumps(data["mock"], indent=2) + "\n")


def verify(root, scenario, plan_path, result_dir):
    data = load(root, scenario)
    plan = json.loads(plan_path.read_text())
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if plan["source_sha"] != sha or plan["project"] != "minimal" or plan["id"] != scenario:
        raise AssertionError("incorrect Job identity")
    if plan["owner"] != {"root": ".", "source": "src", "tests": "tests"}:
        raise AssertionError("Job did not use standalone consumer paths")
    if plan["execution"]["scheduler"] != data["job"]["scheduler"]:
        raise AssertionError("incorrect Job scheduler")
    if set(plan["configuration"]) != {"ci.yml", "build.yml"}:
        raise AssertionError("unexpected consumer configuration dependency")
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


def execute_scenario(root, name, output):
    """Run the actual CI entrypoint with either a real or mocked process call."""
    from cad_reference_ci import ci, runner

    consumer = root.resolve() / "fixtures/minimal/root"
    if not Path(ci.__file__).resolve().is_relative_to(consumer / "modules/ci/src"):
        raise RuntimeError("Scenario must execute the installed consumer copy")
    data = load(root, name)
    if "mock" not in data:
        with root_behaviour(data):
            return ci.run_job(consumer, "minimal", name, data["job"], output)

    # The existing subprocess adapter returns None on success and raises
    # CalledProcessError on failure. Only this test translates YAML exit codes.
    effects = []
    for row in data["mock"]["test.execute"]["side_effect"]:
        if "raise" in row:
            effects.append(FileNotFoundError("Python test process unavailable"))
        elif row["return"] == 0:
            effects.append(None)
        else:
            effects.append(subprocess.CalledProcessError(row["return"], ["python", "-m", "unittest"]))
    with patch.object(runner, "execute_python_tests", autospec=True, side_effect=effects) as execute:
        result = ci.run_job(consumer, "minimal", name, data["job"], output)
        if execute.call_count != data["expected"]["calls"]["test.execute"]:
            raise AssertionError("incorrect number of test process calls")
        expected_patterns = [f"test_{task['task']}.py" for task in data["job"]["tasks"]
                             if task["selected"]]
        actual_patterns = [call.kwargs["pattern"] for call in execute.call_args_list]
        if actual_patterns != expected_patterns:
            raise AssertionError("incorrect test process call order or selection")
    return result


def suite(root, output, reference, branch, selection):
    """Run all finite baseline scenarios together; retain actual task outcomes."""
    from cad_reference_ci.jobs import write_new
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
    if selection != "baseline" and "mock" in load(root, selection):
        raise ValueError("mocked cases are local verification cases, not live workflow scenarios")
    names = ("success", "failure", "skipped", "parallel") if selection == "baseline" else (selection,)
    summary = []
    for name in names:
        data = load(root, name)
        folder = output / name
        result = execute_scenario(root, name, folder)
        job = result["plan"]
        plan_seconds = result["plan_seconds"]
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
