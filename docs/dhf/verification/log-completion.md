# LOG completion-event pilot

Related [reference issue #9](https://github.com/brainboxemb/reference.cad.ci/issues/9) and local issue #5. The generated log branch has an empty schema-1 index. This candidate workflow is deliberately read-only; it must exist on the default branch before workflow_run delivery can be verified. No direct source integration is permitted.

The collector checks out only pinned reference source defe2da9850d43af8b90bcc804d6315850c01b3e, not the triggering PR. It consumes GitHub API metadata for the exact run and attempt, not arbitrary producer artifacts or raw logs. It stores a temporary structured artifact, not a durable public LOG write. CI alone triggers the pilot, preventing collector recursion. No concurrency cancellation is applied to individual run records.

Acceptance: after owner-approved integration, observe a successful CI completion, failure, cancellation, rerun and concurrent delivery. Verify exact run/attempt, no PR code execution and no missing or overwritten records. Then separately qualify the write-enabled same-repository lease publisher. Raw-log retention and publication of producer-reported configuration are not approved by this read-only test. Reference pin is an unpublished bootstrap candidate; replace with a versioned snapshot in the final consumer distribution.

Pre-activation verification: baseline CI discovers checks/test_log_workflow.py and validates trigger, read-only permissions, exact reference checkout, no PR artifact retrieval and no publish flag. The collector now validates the real completion event even in read-only mode and verifies its checkout pin. Missing job inventory retains an explicitly partial attempt. Live delivery remains blocked until this workflow exists on main.
