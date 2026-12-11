"""Shared disposable Git checkout for independent consumer verification."""

from pathlib import Path
import shutil
import subprocess
import tempfile

from cad_model_merge_policy import policy
from cad_reference_ci import ci


REPOSITORY = Path(__file__).resolve().parents[4]
CONSUMER = REPOSITORY / "fixtures/minimal/root"
REPOSITORY_ID = 101
PR_REF = "refs/pull/12/merge"
LIB_PATH = "fixtures/lib/root/src/fixture_library.py"
MODULES = ["branch-cleanup", "ci", "merge-policy", "release", "run-evidence"]


class ConsumerFixture:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        shutil.copyfile(REPOSITORY / "ci.yml", self.root / "ci.yml")
        ignored = shutil.ignore_patterns("__pycache__", "build", ".reference",
                                         ".github", "site", "modules", ".git")
        for name in ("lib", "tool", "cad", "minimal"):
            relative = Path("fixtures") / name / "root"
            shutil.copytree(REPOSITORY / relative, self.root / relative, ignore=ignored)
        shutil.copytree(CONSUMER / "modules", self.root / "modules",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self._git("init", "-b", "main")
        self._git("config", "user.name", "CI Test")
        self._git("config", "user.email", "ci@example.invalid")
        self.base = self._commit("initial")
        self._git("checkout", "-b", "issue/work")
        with (self.root / LIB_PATH).open("a", encoding="utf-8") as stream:
            stream.write("\n# candidate change\n")
        self.head = self._commit("library change")
        self._git("checkout", "main")
        self._git("merge", "--no-ff", "--no-edit", self.head)
        self.merge = self._git("rev-parse", "HEAD")
        self.policy_event_sha = self.merge
        self._git("checkout", "--detach", self.head)
        self.assertTrue(Path(ci.__file__).resolve().is_relative_to(
            CONSUMER / "modules/ci/src"))
        self.assertTrue(Path(policy.__file__).resolve().is_relative_to(
            CONSUMER / "modules/merge-policy/src"))

    def _policy_candidate(self, updates, *, remove=(), draft=False, start=None):
        self._git("checkout", "--detach", start or self.head)
        for name, value in updates.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        for name in remove:
            self._git("rm", "-r", name)
        if not updates and not remove:
            self._git("commit", "--allow-empty", "-m", "empty candidate")
            head = self._git("rev-parse", "HEAD")
        else:
            head = self._commit("candidate policy")
        self._git("checkout", "--detach", self.base)
        self._git("merge", "--no-ff", "--no-edit", head)
        merge = self._git("rev-parse", "HEAD")
        self._git("checkout", "--detach", head)
        self.policy_event_sha = merge
        event = self._pr(draft=draft)
        event["pull_request"]["head"]["sha"] = head
        plan = ci.plan_consumer(self.root, "pull_request", event, event_sha=merge,
                                repository_id=REPOSITORY_ID, source_ref=PR_REF)
        return plan, event

    def _pr(self, source="issue/work", target="dev", draft=True):
        return {"action": "synchronize" if draft else "ready_for_review",
                "number": 12, "repository": {"id": REPOSITORY_ID},
                "pull_request": {"number": 12, "draft": draft,
                    "head": {"ref": source, "sha": self.head, "repo": {"id": REPOSITORY_ID}},
                    "base": {"ref": target, "sha": self.base, "repo": {"id": REPOSITORY_ID}}}}

    def _plan(self, event):
        return ci.plan_consumer(self.root, "pull_request", event, event_sha=self.merge,
                                repository_id=REPOSITORY_ID, source_ref=PR_REF)

    def _commit(self, message):
        self._git("add", "-A")
        self._git("commit", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.STDOUT, text=True).strip()
