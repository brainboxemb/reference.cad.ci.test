"""Independent current GitHub observation for historical PR-run fixtures."""
from functools import lru_cache
import json
import os
from urllib.request import Request, urlopen


@lru_cache(maxsize=4)
def observed_pr(run_id):
    """The original PR was #4; GitHub may remove its association after merge."""
    if run_id not in {48561022293, 48565843920, 48569491099}:
        raise ValueError("unexpected historical fixture run")
    url = ("https://api.github.com/repos/brainboxemb/reference.cad.ci.test/"
           f"actions/runs/{run_id}/attempts/1")
    request = Request(url, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=15) as response:
        run = json.loads(response.read(2 * 1024 * 1024))
    if run["id"] != run_id or run["run_attempt"] != 1 or run["event"] != "pull_request":
        raise AssertionError("unexpected GitHub attempt identity")
    associated = [pr for pr in (run.get("pull_requests") or [])
                  if pr["number"] == 4 and pr["head"]["ref"] == run["head_branch"]
                  and pr["head"]["repo"]["id"] == run["head_repository"]["id"]
                  and pr["base"]["repo"]["id"] == run["repository"]["id"]]
    if len(associated) > 1:
        raise AssertionError("unexpected duplicate fixture PR association")
    return associated[0] if associated else None


def observed_context(run_id):
    return "pr_4" if observed_pr(run_id) else "pr_unknown"
