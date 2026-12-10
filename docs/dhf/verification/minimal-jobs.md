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
