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

## Performance correction — supersedes the earlier matrix preview

The owner rejected per-task runners and one workflow run per scenario. The baseline trigger now runs success, failure, skipped and parallel together on one machine, with one setup and one retained artifact. Planning, actual task execution and independent verification run in the same software entrypoint. Local parallel execution is only used for the parallel scenario. Expected failures are retained as actual task and scenario failures; the baseline suite passes only if all expectations match. The explicit manual failure scenario still fails the GitHub workflow. Actual cancellation and rerun are exceptional lifecycle tests, not part of the finite baseline. Historical matrix runs remain evidence of the rejected architecture. Grouped suite artifact ingestion uses one bounded archive download; the public write projection excludes producer data. Record actual measured setup, suite and task durations before further optimization.

## Measured baseline

Actual run 48598925587, fixture 7823c77087e71ab4a98924ee6d3a5a228a9438d1: one runner, four scenarios, seven task results, 0.628 s suite time, 14 s GitHub wall duration (API completion proxy), 11 s job duration. All four scenarios verified. One artifact, ID 16431085170, 6226 bytes. Prior matrix runs used four/five runner jobs for a single scenario and took 43/51 s respectively; these are different workloads, so do not present an exact like-for-like speedup. The measured baseline separates actual suite time from orchestration overhead. Grouped LOG acceptance reads this exact historical run. Remaining regular CI runner fragmentation is outside this correction and requires its own measured baseline.

## Current fixture layout

The product is `fixtures/minimal/root/`. Scenario definitions, selection and independent verification are under `fixtures/minimal/test/`. The product owns executable task files only; scenario expectations are not part of the product configuration. Repository-local CI calls the fixture entrypoint. The manual Scenario CI uses the same entrypoint. Historical matrix and split-runner descriptions above are retained as development evidence, not the current implementation.
