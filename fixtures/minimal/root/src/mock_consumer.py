"""Minimal consumer behavior; the reference runner is unaware of this mock."""
import json
import os
import time


def run_operation(operation, case):
    raw = os.environ.get("MINIMAL_ROOT_BEHAVIOUR")
    if raw is None:
        raise RuntimeError("missing scenario root behavior")
    behavior = json.loads(raw)[operation]
    if (set(behavior) != {"exit_code", "delay_seconds"}
            or type(behavior["exit_code"]) is not int
            or behavior["exit_code"] not in (0, 1)
            or type(behavior["delay_seconds"]) is not int
            or not 0 <= behavior["delay_seconds"] <= 90):
        raise ValueError("invalid root operation behavior")
    if behavior["delay_seconds"]:
        time.sleep(behavior["delay_seconds"])
    if behavior["exit_code"]:
        case.fail(f"Mocked consumer operation {operation} failed")
