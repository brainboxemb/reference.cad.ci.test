"""Prepare the standalone hosted library trial without changing Git refs."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess


_FIXTURE = "fixtures/lib/root/"
_HOSTED = "fixtures/lib/test/hosted/"
_TEMPLATE = _HOSTED + "ci.yml"
_MARKER = _HOSTED + "modules.md"
_VERIFIER = _HOSTED + "verify.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-sha", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    control = Path(__file__).resolve().parents[4]
    try:
        result = prepare(control, args.reference_sha, args.output)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


def prepare(control, reference_sha, output):
    """Export the exact committed fixture and pin a separately verified runtime."""
    control = Path(control).resolve()
    output = Path(output)
    if not re.fullmatch(r"[0-9a-f]{40}", reference_sha):
        raise ValueError("reference revision must be an exact lowercase Git SHA")
    if output.exists() or output.is_symlink():
        raise ValueError("output must not exist")
    output = output.resolve()
    if output.is_relative_to(control):
        raise ValueError("output must be outside the control checkout")
    if Path(_git(control, "rev-parse", "--show-toplevel").decode().strip()) != control:
        raise ValueError("control must be the test repository root")
    revision = _git(control, "rev-parse", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("invalid control revision")
    paths = (_FIXTURE.rstrip("/"), _TEMPLATE, _MARKER, _VERIFIER)
    _require_clean(control, paths)
    blobs = _committed_files(control, revision, paths)
    if not {_TEMPLATE, _MARKER, _VERIFIER} <= blobs.keys():
        raise ValueError("missing hosted trial input")
    files = {name.removeprefix(_FIXTURE): data for name, data in blobs.items()
             if name.startswith(_FIXTURE)}
    if not {"ci.yml", "build.yml", "src/fixture_library.py", "tests/test_library.py"} <= files.keys():
        raise ValueError("missing standalone library fixture input")
    if any(name.startswith(("modules/", ".github/")) for name in files):
        raise ValueError("fixture contains trial infrastructure")
    files["modules/README.md"] = blobs[_MARKER]
    workflow = blobs[_TEMPLATE].decode("utf-8")
    workflow = _pin(workflow, "REFERENCE_SHA", reference_sha)
    workflow = _pin(workflow, "VERIFICATION_SHA", revision)
    files[".github/workflows/ci.yml"] = workflow.encode("utf-8")
    _require_clean(control, paths)
    if _git(control, "rev-parse", "HEAD").decode().strip() != revision:
        raise ValueError("control revision changed during preparation")
    output.mkdir()
    for name, data in sorted(files.items()):
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
    return {
        "reference_sha": reference_sha,
        "verification_sha": revision,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())},
    }


def _committed_files(control, revision, paths):
    entries = _git(control, "ls-tree", "-r", "-z", revision, "--", *paths)
    result = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        name = raw_name.decode("utf-8")
        path = PurePosixPath(name)
        if (mode != "100644" or kind != "blob" or path.is_absolute()
                or ".." in path.parts or "\\" in name):
            raise ValueError(f"invalid trial input: {name}")
        result[name] = _git(control, "cat-file", "blob", oid)
    return result


def _require_clean(control, paths):
    if _git(control, "status", "--porcelain=v1", "--untracked-files=all",
            "--ignored=matching", "--", *paths):
        raise ValueError("trial inputs must be clean committed files")


def _pin(workflow, name, revision):
    pattern = rf"(?m)^(      {name}: )[0-9a-f]{{40}}$"
    result, count = re.subn(pattern, lambda match: match[1] + revision, workflow)
    if count != 1:
        raise ValueError(f"expected exactly one explicit {name} pin")
    return result


def _git(control, *args):
    return subprocess.check_output(["git", "-C", str(control), *args])


if __name__ == "__main__":
    main()
