# Minimal Job scenarios

The owner requests a manual Scenario CI trigger that creates a custom Job and a separate asynchronous LOG workflow. The fixture has no CAD engine dependency. The Scenario owns expected outcomes; the Job contains only executable selection. GitHub schedules the matrix, with fail-fast false, and each task propagates its actual result. Expected failure does not turn a failed workflow green. Independent receipt verification checks exact source, Job digest, task IDs and expected results.

| Scenario | Tasks | Expected run |
|---|---|---|
| success | pass | success |
| failure | fail | failure |
| skipped | pass + unselected failure | success |
| parallel | two passes + failure | failure |
| cancel | bounded wait, manually cancel | cancelled |

Normal PR Checks run the real task subprocesses for the four finite scenarios; they verify the cancel plan without waiting. Live workflow dispatch, actual parallel execution, cancellation, rerun and completed-run LOG ingestion require a MAIN workflow and separate live tests. The temporary initial reference branch override selects reference PR #18 and must be removed after that reference integrates. Ordinary library/tool host checks remain independent. Minimal is job-only; deliberate failure must never enter routine host discovery.

## Live PR preview

Relevant changes trigger a real read-only Scenario CI preview using the skipped scenario. GitHub schedules the selected success task and unselected failure task as separate matrix jobs. The manual trigger retains all five scenarios. The temporary initial PR override also applies here. Full reruns are the supported scenario rerun mode in this pilot: re-run all jobs so the plan and all receipts have the new attempt identity. Partial rerun support is open; never substitute previous-attempt receipts without explicit provenance. LOG accepts both workflow paths but remains read-only until default-branch delivery tests pass.
