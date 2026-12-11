"""Independently verify the installed reference's current hosted change evidence."""

import json
import os
from pathlib import Path
import subprocess
import sys


def verify_hosted_changes(root, installed, reference_sha, output):
    """Check actual GitHub event evidence, not a synthetic event or product run."""
    root, installed = root.resolve(), installed.resolve()
    event_name = os.environ["GITHUB_EVENT_NAME"]
    event_sha = os.environ["GITHUB_SHA"]
    event_ref = os.environ["GITHUB_REF"]
    repository_id = int(os.environ["GITHUB_REPOSITORY_ID"])
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    checkout = _git(root, "rev-parse", "HEAD").decode().strip()
    if checkout != os.environ["EXPECTED_SOURCE_SHA"]:
        raise RuntimeError("actual hosted checkout differs from acceptance source")
    status = _git(root, "status", "--porcelain", "--untracked-files=no")
    env = dict(os.environ, PYTHONPATH=str(installed / "modules/ci/src"),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    result = json.loads(subprocess.check_output(
        [sys.executable, "-P", "-m", "cad_reference_ci.ci", "--root", str(root),
         "--plan-changes", "--change-entries"], cwd=installed, env=env))
    expected = {"event": event_name, "action": None, "repository_id": repository_id,
                "source_repository_id": repository_id, "source_branch": None,
                "target_branch": None, "draft": None, "event_sha": event_sha,
                "checkout_sha": checkout, "source_sha": checkout, "target_sha": None,
                "comparison_base": None, "comparison_head": None,
                "changed_paths": None, "change_entries": None, "comparison_reason": None}
    if event["repository"]["id"] != repository_id:
        raise RuntimeError("hosted repository ID mismatch")
    if event_name == "pull_request":
        row = event["pull_request"]
        if (row["head"]["sha"] != checkout or event_ref != f"refs/pull/{row['number']}/merge"
                or row["base"]["repo"]["id"] != repository_id):
            raise RuntimeError("unexpected hosted PR checkout")
        expected.update(action=event["action"], draft=row["draft"],
                        source_repository_id=row["head"]["repo"]["id"],
                        source_branch=row["head"]["ref"], target_branch=row["base"]["ref"],
                        source_sha=row["head"]["sha"], target_sha=row["base"]["sha"])
        bases = _git(root, "merge-base", "--all", row["base"]["sha"], checkout).decode().split()
        if len(bases) != 1:
            raise RuntimeError("expected unique actual PR merge base")
        _comparison(root, expected, bases[0], checkout, "PR_HEAD_MERGE_BASE")
    elif event_name in ("push", "workflow_dispatch"):
        if event_sha != checkout or not event_ref.startswith("refs/heads/"):
            raise RuntimeError("unexpected hosted branch checkout")
        expected["source_branch"] = event_ref.removeprefix("refs/heads/")
        if event_name == "workflow_dispatch":
            if event["ref"] not in (expected["source_branch"], event_ref):
                raise RuntimeError("unexpected hosted dispatch ref")
            expected["comparison_reason"] = "MANUAL_DISPATCH"
        else:
            if event["ref"] != event_ref or event["after"] != checkout:
                raise RuntimeError("unexpected hosted push identity")
            before = event["before"]
            ancestor = subprocess.run(
                ["git", "-C", str(root), "merge-base", "--is-ancestor", before, checkout],
                capture_output=True, check=False)
            if ancestor.returncode == 0:
                _comparison(root, expected, before, checkout, "PUSH_ANCESTOR")
            else:
                expected["comparison_reason"] = ("PUSH_BEFORE_NOT_ANCESTOR"
                                                 if ancestor.returncode == 1
                                                 else "PUSH_BEFORE_UNAVAILABLE")
    else:
        raise RuntimeError("unexpected hosted acceptance event")
    if result != expected:
        differing = sorted(key for key in result.keys() | expected.keys()
                           if result.get(key) != expected.get(key))
        raise RuntimeError(f"actual hosted change evidence mismatch: {differing}")
    if (_git(root, "rev-parse", "HEAD").decode().strip() != checkout
            or _git(root, "status", "--porcelain", "--untracked-files=no") != status):
        raise RuntimeError("hosted evidence changed the checkout")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"reference_sha": reference_sha, "run_id": int(os.environ["GITHUB_RUN_ID"]),
                   "run_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
                   "event_ref": event_ref, "evidence": result},
                  stream, sort_keys=True, indent=2)
        stream.write("\n")


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def _tree_modes(root, sha):
    result = {}
    for entry in _git(root, "ls-tree", "-r", "-z", sha).split(b"\0"):
        if entry:
            header, name = entry.split(b"\t", 1)
            result[name.decode()] = header.split()[0].decode()
    return result


def _comparison(root, expected, base, head, reason):
    # Independently use name-status and the two tree inventories, not raw diff records.
    raw = _git(root, "diff", "--name-status", "--no-renames", "--ignore-submodules=none",
               "-z", base, head).split(b"\0")
    if raw[-1] != b"" or len(raw[:-1]) % 2:
        raise RuntimeError("invalid Git name-status inventory")
    old, new = _tree_modes(root, base), _tree_modes(root, head)
    rows = []
    for status, name in zip(raw[:-1:2], raw[1:-1:2]):
        path = name.decode()
        rows.append({"path": path, "status": status.decode(),
                     "old_mode": old.get(path, "000000"), "new_mode": new.get(path, "000000")})
    rows.sort(key=lambda row: row["path"])
    expected.update(comparison_base=base, comparison_head=head, comparison_reason=reason,
                    changed_paths=[row["path"] for row in rows], change_entries=rows)
