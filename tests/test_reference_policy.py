"""Independent acceptance matrix for the candidate policy; no GitHub writes."""

import unittest

from cad_model_merge_policy.policy import MergePolicyError, merge_method
from cad_model_branch_cleanup.config import CleanupConfig
from cad_model_branch_cleanup.policy import eligible_post_merge, eligible_sweep


CONFIG = CleanupConfig("main", "dev", ("issue/", "fix/", "feature/", "docs/", "chore/", "release/"))


class ReferenceMergeTests(unittest.TestCase):
    def test_allowed_routes(self):
        for head, base, expected in (
            ("issue/42-fixture", "dev", "squash"),
            ("fix/42-fixture", "exp", "squash"),
            ("dev", "main", "merge"),
            ("main", "dev", "merge"),
            ("dev", "exp", "merge"),
            ("exp", "dev", "merge"),
            ("release/v1.0", "main", "squash"),
            ("docs/42-plan", "main", "squash"),
        ):
            with self.subTest(head=head, base=base):
                self.assertEqual(expected, merge_method(head=head, base=base))

    def test_denied_routes(self):
        for head, base in (
            ("exp", "main"), ("main", "exp"), ("issue/42-fixture", "main"),
            ("build", "dev"), ("gh-pages", "main"), ("test", "dev"),
            ("review/42-fixture", "dev"), ("release/v1.0", "exp"),
        ):
            with self.subTest(head=head, base=base), self.assertRaises(MergePolicyError):
                merge_method(head=head, base=base)


class ReferenceCleanupTests(unittest.TestCase):
    def test_protected_and_unknown_refs(self):
        for branch in ("main", "dev", "exp", "build", "gh-pages", "test", "snapshot/step0001", "review/42"):
            with self.subTest(branch=branch):
                self.assertFalse(eligible_sweep(branch=branch, has_open_pr=False,
                                                has_merged_pr_to_target=True, config=CONFIG))

    def test_open_or_unmerged_work_is_retained(self):
        for opened, merged in ((True, True), (True, False), (False, False)):
            with self.subTest(opened=opened, merged=merged):
                self.assertFalse(eligible_sweep(branch="issue/42", has_open_pr=opened,
                                                has_merged_pr_to_target=merged, config=CONFIG))

    def test_post_merge_requires_own_repository_and_merged_pr(self):
        for same, merged in ((False, True), (True, False), (False, False)):
            with self.subTest(same=same, merged=merged):
                self.assertFalse(eligible_post_merge(head="issue/42", base="dev",
                                 same_repository=same, merged=merged, config=CONFIG))

    def test_valid_cleanup_candidate(self):
        self.assertTrue(eligible_post_merge(head="issue/42", base="exp",
                         same_repository=True, merged=True, config=CONFIG))


if __name__ == "__main__":
    unittest.main()
