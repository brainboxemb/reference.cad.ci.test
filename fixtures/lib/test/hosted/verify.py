"""Independently verify one actual hosted standalone library consumer result."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = verify(args.consumer.resolve(), args.runtime.resolve(),
                    args.plan, args.result)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(record, indent=2, sort_keys=True), flush=True)


def verify(consumer, runtime, independent_plan, result_directory):
    """Check explicit fixture expectations without importing reference code."""
    control = Path(__file__).resolve().parents[2]
    reference_sha = os.environ["REFERENCE_SHA"]
    verification_sha = os.environ["VERIFICATION_SHA"]
    _equal("verification revision", _git(control, "rev-parse", "HEAD").strip(),
           verification_sha)
    _equal("reference revision", _git(runtime / "reference", "rev-parse", "HEAD").strip(),
           reference_sha)
    installed = _read(runtime / ".reference/installed.json")
    _equal("installed reference", installed["source_sha"], reference_sha)
    _equal("installed version", installed["version"], "0.0.0")

    conclusion = _expected_fixture(consumer, control, reference_sha, verification_sha)
    plan = _read(result_directory / "consumer-plan.json")
    _equal("recomputed plan", _read(independent_plan), plan)
    _equal("source event", plan["source"], _expected_source(consumer))
    source_sha = plan["source"]["checkout_sha"]
    _equal("scope", plan["scope"], "full")
    _equal("scope reason", plan["scope_reason"], "FIXTURE_FULL_SCOPE")
    _equal("route", plan["route"], {"policy": "integrated", "kind": "permanent",
                                    "source": "exp", "target": None})
    config = {name: hashlib.sha256((consumer / name).read_bytes()).hexdigest()
              for name in ("ci.yml", "build.yml")}
    _equal("configuration", plan["configuration"], config)
    _equal("selected modules", plan["modules"]["include"], [])
    _equal("selected products", plan["host_checks"]["include"], [{"project": "default"}])
    execution = plan["execution"]
    _equal("scheduler", execution["scheduler"], "local")
    _equal("fail-fast", execution["fail_fast"], False)
    _equal("setup dependencies", execution["dependencies"], [])
    subject = "project:default:host-tests"
    _equal("selected work", execution["checks"], [
        {"subject": subject, "cwd": ".", "source": "src", "tests": "tests",
         "requires": []}])
    digest = plan["plan_sha256"]
    _equal("plan digest", digest, _digest({key: value for key, value in plan.items()
                                         if key != "plan_sha256"}))
    policy = _read(result_directory / "policy.json")
    _equal("permanent policy receipt", policy, {
        "target_sha": None, "source_sha": source_sha, "basis": "permanent-event",
        "plan_sha256": digest, "verified_paths": ["ci.yml"]})
    identity = {"source_sha": source_sha, "plan_sha256": digest, "policy_target_sha": None}
    setup = _read(result_directory / "setup.json")
    _equal("setup status", setup["status"], "skipped")
    _equal("setup reason", setup["result_reason"], "NO_MODULE_DEPENDENCIES")
    _equal("setup dependencies", setup["dependencies"], [])
    receipt_path = "checks/project/default/result.json"
    receipt = _read(result_directory / receipt_path)
    result = _read(result_directory / "consumer-result.json")
    for record in (setup, receipt, result):
        _equal("result identity", {key: record[key] for key in identity}, identity)
    _equal("owner selection", receipt["selected"], True)
    _equal("owner", receipt["subject"], subject)
    _equal("owner status", receipt["status"], conclusion)
    _equal("owner exit code", receipt["exit_code"], 0 if conclusion == "success" else 1)
    _equal("owner result reason", receipt["result_reason"],
           "PROCESS_PASSED" if conclusion == "success" else "PROCESS_FAILED")
    _equal("selected count", result["selected_count"], 1)
    _equal("aggregate status", result["conclusion"], conclusion)
    _equal("aggregate owners", result["checks"],
           [{"subject": subject, "status": conclusion, "receipt": receipt_path}])
    _equal("clean consumer", _git(consumer, "status", "--porcelain=v1",
                                  "--untracked-files=all", "--ignored=matching"), "")
    return {"schema": 1, "kind": "hosted-consumer-fixture-verification",
            "repository_id": int(os.environ["GITHUB_REPOSITORY_ID"]),
            "run_id": int(os.environ["GITHUB_RUN_ID"]),
            "run_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
            "source_sha": source_sha, "reference_sha": reference_sha,
            "verification_sha": verification_sha, "plan_sha256": digest,
            "source_ref": os.environ["GITHUB_REF"], "expected_conclusion": conclusion,
            "observed_conclusion": result["conclusion"], "status": "success"}


def _expected_fixture(consumer, control, reference_sha, verification_sha):
    """Check all standalone consumer inputs against the pinned control source."""
    fixture = control / "root"
    source = "src/fixture_library.py"
    product = ("README.md", "ci.yml", "build.yml", source, "tests/test_library.py")
    marker = "modules/README.md"
    workflow = ".github/workflows/ci.yml"
    expected = set(product) | {marker, workflow}
    actual = set(filter(None, _git(consumer, "ls-tree", "-r", "--name-only",
                                   "-z", "HEAD").split("\0")))
    _equal("complete consumer file inventory", actual, expected)
    for name in sorted(expected):
        path = consumer / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"invalid consumer file: {name}")
        mode = _git(consumer, "ls-tree", "HEAD", "--", name).split()[0]
        _equal(f"mode of {name}", mode, "100644")
    baseline = (fixture / source).read_bytes()
    failure = baseline.replace(b"return width * height", b"return width + height")
    if baseline == failure:
        raise RuntimeError("expected fixture multiplication")
    actual_source = (consumer / source).read_bytes()
    if actual_source not in (baseline, failure):
        raise RuntimeError("unknown fixture product variant")
    for name in product:
        if name != source:
            _equal(name, (consumer / name).read_bytes(), (fixture / name).read_bytes())
    hosted = control / "test/hosted"
    _equal(marker, (consumer / marker).read_bytes(), (hosted / "modules.md").read_bytes())
    template = (hosted / "ci.yml").read_text(encoding="utf-8").splitlines(keepends=True)
    pins = {"      REFERENCE_SHA: ": reference_sha,
            "      VERIFICATION_SHA: ": verification_sha}
    for prefix, revision in pins.items():
        matches = [index for index, line in enumerate(template) if line.startswith(prefix)]
        _equal(f"pin count for {prefix}", len(matches), 1)
        template[matches[0]] = prefix + revision + "\n"
    _equal(workflow, (consumer / workflow).read_bytes(), "".join(template).encode("utf-8"))
    return "success" if actual_source == baseline else "failure"


def _expected_source(consumer):
    event = _read(Path(os.environ["GITHUB_EVENT_PATH"]))
    sha = _git(consumer, "rev-parse", "HEAD").strip()
    repository_id = int(os.environ["GITHUB_REPOSITORY_ID"])
    ref = os.environ["GITHUB_REF"]
    _equal("actual event name", os.environ["GITHUB_EVENT_NAME"], "push")
    _equal("actual event ref", ref, "refs/heads/exp")
    _equal("event checkout", os.environ["GITHUB_SHA"], sha)
    _equal("push ref", event["ref"], ref)
    _equal("push after", event["after"], sha)
    _equal("event repository", event["repository"]["id"], repository_id)
    before = event["before"]
    # Every controlled EXP trial advances an existing ref by fast-forward.
    subprocess.run(["git", "-C", str(consumer), "merge-base", "--is-ancestor",
                    before, sha], check=True)
    changed = sorted(filter(None, _git(consumer, "diff", "--name-only",
                                       "--no-renames", "-z", before, sha).split("\0")))
    return {"event": "push", "action": None, "repository_id": repository_id,
            "source_repository_id": repository_id, "source_branch": "exp",
            "target_branch": None, "draft": None, "event_sha": sha,
            "checkout_sha": sha, "source_sha": sha, "target_sha": None,
            "event_ref": ref, "comparison_base": before, "comparison_head": sha,
            "changed_paths": changed, "comparison_reason": "PUSH_ANCESTOR"}


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def _equal(label, actual, expected):
    if actual != expected:
        raise RuntimeError(f"{label} differs: expected {expected!r}, observed {actual!r}")


if __name__ == "__main__":
    main()
