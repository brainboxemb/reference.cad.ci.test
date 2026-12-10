"""Resolve one explicit reference branch and record the actual checked-out commit."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml


REPOSITORY = "brainboxemb/reference.cad.ci"


def branch_target(config, requested=""):
    if (not isinstance(config, dict) or config.get("schema") != 1
            or not isinstance(config.get("reference"), dict)):
        raise ValueError("invalid local reference configuration")
    reference = config["reference"]
    if reference.get("repository") != REPOSITORY or reference.get("candidate_version") != "0.0.0":
        raise ValueError("invalid reference repository or candidate identity")
    branch = requested or reference.get("branch")
    if (not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch)
            or branch.startswith("refs/") or branch == "HEAD"
            or subprocess.run(["git", "check-ref-format", "refs/heads/" + branch],
                              capture_output=True).returncode):
        raise ValueError("invalid reference branch")
    return branch


def read_config():
    return yaml.safe_load(Path("_local_root/ci.yml").read_text(encoding="utf-8"))


def record(branch, checkout, output):
    if branch != branch_target(read_config(), branch):
        raise ValueError("invalid selected branch")
    sha = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"],
                                  text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("invalid checkout revision")
    payload = {"schema": 1, "repository": REPOSITORY, "branch": branch,
               "reference_sha": sha, "candidate_version": "0.0.0"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2)
        stream.write("\n")
    return sha


def install_fixture_roots(checkout, fixtures):
    """Assemble once and install exact reference bytes in each consumer root."""
    checkout = checkout.resolve()
    revision = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    selection = json.loads((checkout / "distribution/selection.json").read_text())
    # Consumer configuration belongs to the fixture, not the reference example.
    selection.pop("ci.yml")
    env = dict(os.environ, PYTHONPATH=str(checkout / "modules/release/src"))
    with tempfile.TemporaryDirectory(prefix="fixture-reference-") as tmp:
        folder = Path(tmp)
        selected = folder / "selection.json"
        selected.write_text(json.dumps(selection))
        archive = folder / "reference.zip"
        common = ["--source-sha", revision, "--version", "0.0.0", "--selection", str(selected)]
        subprocess.run([sys.executable, "-m", "cad_reference_release", "assemble",
                        "--repository", str(checkout), "--output", str(archive), *common],
                       env=env, check=True)
        for fixture in fixtures:
            if fixture not in ("minimal", "lib", "cad", "tool"):
                raise ValueError("unknown fixture")
            root = Path("fixtures") / fixture / "root"
            subprocess.run([sys.executable, "-m", "cad_reference_release", "install",
                            "--archive", str(archive), "--root", str(root), *common],
                           env=env, check=True)
    return revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    target = sub.add_parser("target")
    target.add_argument("--requested", default="")
    target.add_argument("--github-output", type=Path, required=True)
    observed = sub.add_parser("record")
    observed.add_argument("--branch", required=True)
    observed.add_argument("--checkout", type=Path, required=True)
    observed.add_argument("--output", type=Path, required=True)
    observed.add_argument("--github-output", type=Path, required=True)
    install = sub.add_parser("install-fixtures")
    install.add_argument("--checkout", type=Path, required=True)
    install.add_argument("--fixture", action="append", required=True)
    args = parser.parse_args()
    if args.command == "install-fixtures":
        install_fixture_roots(args.checkout, args.fixture)
        return
    if args.command == "target":
        value = "branch=" + branch_target(read_config(), args.requested)
    else:
        value = "sha=" + record(args.branch, args.checkout, args.output)
    with args.github_output.open("a", encoding="utf-8") as stream:
        stream.write(value + "\n")
    print(value)


if __name__ == "__main__":
    main()
