# Test Plan — CAD CI reference

## Objective

Verify that a consumer can install the reference, run the requested CI action and record the result. Test the reference source in its own repository; test the installed copy here. Do not repeat source Unit Tests.

## Test environments

Each fixture has a consumer `root/` and an independent `test/` directory. Install one selected reference revision into the consumer root before execution. Preserve its ci.yml, build.yml and product files. The Scenario supplies the Job, the root behavior and the expected results.

## Tests

| Test | Method | Expected result |
| --- | --- | --- |
| Reference selection | Resolve the requested branch and record the exact revision | Every installed file belongs to that revision |
| Installation | Assemble and install the snapshot; compare hashes and inventory | No missing, changed or extra reference files; installed shared-module entrypoint attempts every module after a process error |
| Event and change evidence (CI-01/CI-03) | Call the installed top-level read-only planner on temporary real Git histories representing PR head, synthetic merge, push and dispatch; mock only product execution | Exact identity and full changed paths match independently defined commits; rename/delete and gitlink pin changes preserved, shallow history/unavailable distinct from empty, invalid event/checkout rejected; the installed hosted CLI returns the same evidence; explicitly requested Draft incremental paths remain separate from the complete comparison; no product process starts. See the [minimal Test Plan](../../../fixtures/minimal/test/TEST_PLAN.md#event-and-change-evidence). |
| Module ownership selection (CI-04) | Call the installed top-level read-only planner using actual installed module metadata, explicit path lists and unavailable/empty comparisons | Exact selected/excluded IDs and reasons; shared watch selects all matching owners, unowned paths select all, empty selects none, no product process or dependency installation. |
| Integrated consumer planning (CI-01/CI-02) | Call the full installed CI and merge-policy entrypoints on a disposable clean Git checkout containing the actual aggregate fixture metadata | Valid integrated routes produce complete source evidence and the expected module/host selections. Temporary Draft is affected; verified product and shared-module test ownership avoid unrelated checks while watches and unknown paths remain conservative. Ready, permanent and manual are full. Foreign/forbidden routes reject before product planning, dirty checkout and unsupported branch roles reject; reference-local issue-to-main is distinct. Exact committed configuration inventory, planned owner paths, shared dependency request, observed Python runtime and digest are independently checked; altered plan/configuration cannot verify. No provisioning or product process. |
| PR policy verification (CI-01/CI-02/CI-08) | Verify a retained plan against the exact PR target using real committed histories and installed CI | Complete read-only review of the declared target and candidate policy inventory with exact blob IDs/modes; ordinary branch-bound requests excluded; changed, deleted or added durable metadata still rejects execution, unavailable or malformed target rejected before product setup; PR review remains PR-only. |
| Isolated plan-bound execution (CI-08/CI-09/CI-10/CI-11/CI-14) | Execute the verified retained PR or permanent-event plan using installed CI, real focused tests and controlled process/setup failures | Permanent branch execution retains full fixture scope and exact event source with no PR target; selected owner paths and outcomes match; exclusions start no process, shared setup once, only checks requiring a failed setup are blocked and independent modules/host checks continue, exact receipts and aggregate result retained, missing or changed receipts prevent completion; completed evidence can be checked read-only against an independent plan/event, with exact byte digests, observed runtime and outcome consistency; unapproved policy, altered plan, hidden checkout state and invalid output reject. The hosted CLI reuses the event reader and reports actual success/failure exit codes. A separate installed-reference plan-file handoff verifies external invocation, candidate shadow imports and real focused execution without activating a consumer workflow. |
| Required versus requested host scope (CI-02/CI-05) | Call the installed read-only planner on the four actual fixture roots and a disposable copy with branch-bound requests; do not mock planning | Full scope requires lib and tool; affected scope follows ownership; a matching request adds an enabled owner, stale/unbound requests do not; explicit Jobs and CAD remain excluded. Invalid declarations and paths reject. No product setup or execution. |
| Project host tests | Run the installed top-level project entrypoint with full and focused selection; use real tests for the full selection and controlled process errors for failure cases | Full selection runs lib and tool, not CAD or minimal. Focused library selection runs lib only. A failed library test or process-start error does not skip tool. The batch fails, and each project keeps its own result file. |
| Standalone host tests | Run the installed project entrypoint from each consumer root, without a parent configuration argument | Library and tool pass their real host tests; CAD and job-only minimal record the corresponding exclusion reasons and produce no host-test result. Outputs use build/test/host-tests.json, without a project subdirectory. A verified empty changed-path list selects no project and creates no host result for either layout. |
| CI Job | [Minimal Test Plan](../../../fixtures/minimal/test/TEST_PLAN.md) | Success, failure, skip and parallel results match; ordered mock calls return the specified sequence; process-start error does not skip independent tasks; cancellation plan is valid |
| LOG | Read the current Scenario results with controlled GitHub responses; append to a temporary archive | Correct run/attempt, task results and scope; public metadata only; repeat does not change archive |
| Pages | Build and check the installed website | Expected pages exist; no deployment |

The focused consumer execution example is retained as an independent acceptance artifact with exact test source and reference identity. This is diagnostic evidence from a disposable fixture, not a production CI result; no LOG import is enabled for it.

The LOG check uses the real plans and receipts produced by this run, not downloaded historical artifacts. The GitHub response is mocked. The local archive uses real Git objects. Source-level archive and collector error cases remain covered by reference Unit Tests.

## Execution

PR Checks use one runner, one checkout of the selected reference and one Python setup. The entrypoint is [ci.py](../../../_local_root/modules/ci/src/ci.py). It runs the tests above and retains their results. Manual Scenario CI executes only the selected Scenario (or the four finite baseline Scenarios). A real GitHub cancellation or completed-run delivery test is run separately when required; it is not part of routine acceptance.

## Acceptance

All selected checks must pass. Report the exact source and reference SHA, the measured test duration and any missing evidence. Actual product CAD builds, live cancellation and new publication behavior are not verified by the local mocked LOG test. Do not add historical scans or recovery tests to this plan.

[Earlier Test Reports](https://github.com/brainboxemb/reference.cad.ci.test/tree/173648c01629e5b23e8274b467190e0bee958a5a/docs/dhf/verification) are preserved at the last revision before consolidation. They are not part of the current Test Plan.
