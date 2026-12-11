# Test Plan — minimal consumer

## Purpose
Prove that a minimal consumer runs the selected reference's CI implementation from its own installed copy. This is not a test of the reference source checkout or of the test repository's own CI.

## Setup
- Select one exact reference revision and assemble its candidate snapshot (0.0.0).
- Install the applicable snapshot files under `fixtures/minimal/root/`; preserve the consumer's own ci.yml and product files.
- Keep the external Scenario definitions in `fixtures/minimal/test/scenarios/`. Use one runner and one Python environment.
- Execute the Job with the consumer root as its configuration and execution root. Do not import CI implementation from the reference checkout or read the enclosing multi-root ci.yml.
- Verify installed file inventory and SHA-256 hashes, actual module import origin, and exact reference/source identity.

## Scenario inputs

Every Scenario supplies three independent sections:

- `job`: the requested CI action, scheduler and task selection.
- `root.behaviour`: input to the consumer's mocked operations, including the requested process outcome (0 or 1) and bounded delay (0–90 seconds).
- `expected`: the outcomes to verify, never passed to the consumer or used to choose its behavior.

The first supported action is `test`, using the actual installed CI Job implementation. Both success and failure use exactly the same Job request and root test code. The external test supplies root behavior through a scoped process environment variable. The root owns the mock and does not import the external test. The reference runner starts real test subprocesses and observes their actual exit status. The Scenario selects existing unittest files by name: `consumer` selects `tests/test_consumer.py`, `secondary` selects `tests/test_secondary.py`. The reference resolves these directly; no tasks.yml or replacement registry exists. Verify the absent registry and the exact local ci.yml/build.yml configuration hashes. Build, publication and timeout behavior are not implemented by this slice.

## Mocked module calls

The Scenario can alternatively supply `mock` instead of `root.behaviour`. [sequence.yml](scenarios/sequence.yml) defines ordered exit codes for the existing Python test process call, using `unittest.mock.patch` and `side_effect`. The top-level Python CI entrypoint runs the real planning, scheduler, task selection and result recording. No consumer test subprocess is started in this case.

The local sequence test requests three selected calls to the same test and one unselected call. The selected calls return 0, 0 and 1; the skipped task must not consume a response. Verify all four task receipts, overall failure, call order and exactly three calls. Ordered effects are supported only with the sequential scheduler. Unknown mock targets and invalid response types are rejected. [process_error.yml](scenarios/process_error.yml) raises a standard FileNotFoundError on the second process call, then returns success on the third. The runner must record success, failure, success and return overall failure. No actual missing interpreter or waiting period is needed. A real timeout is not configured. The independent verification runs this case separately from the real-process baseline and its LOG artifact. Build and other external dependencies are not implemented or mocked yet.

## Test cases

| Scenario | Input | Expected |
| --- | --- | --- |
| [success](scenarios/success.yml) | One selected test; root exit code 0 | Success; one successful receipt |
| [failure](scenarios/failure.yml) | Same selected test; root exit code 1 | Failure; one failed receipt |
| [skipped](scenarios/skipped.yml) | Two operations: primary selected, secondary unselected (mocked failure) | Success; one successful receipt and one skipped receipt; no process for the unselected task |
| [parallel](scenarios/parallel.yml) | Three selected tasks: primary, secondary, primary; mocked codes 0, 1, 0 | Failure; three receipts with success, failure, success |
| [cancel](scenarios/cancel.yml) | Same primary operation, 90-second mocked delay | Separate workflow cancellation; no fabricated completion |

The Scenario YAML files are the exact inputs and expectations. [scenario.py](scenario.py) calls the installed top-level CI entrypoint and independently verifies Job identity, selected tasks, plan digest, receipts and actual exit status. [test_scenarios.py](verification/test_scenarios.py) checks the installed roots, the same-Job input changes, ordered mock responses and a process-start error. The four real-process baseline cases are executed once by the suite; cancellation planning is checked without waiting. Actual cancellation is a separate lifecycle test.

## Event and change evidence

Implementation: [test_changes.py — ChangePlanningTests](verification/test_changes.py).

Run the installed `cad_reference_ci.ci.plan_changes` entrypoint against a disposable Git repository created by independent verification. Create a base commit, diverging base and PR commits, a real two-parent merge, a rename from executable YAML to Markdown, a deleted test and an empty commit. Supply the actual commit IDs in small GitHub-shaped event payloads, with a fixed test repository ID and branch refs. Expected paths are specified independently from the diff command. Patch the installed product test process boundary and assert zero calls for every case; Git commands run for real. Verify the import origin is the installed minimal consumer.

| Case | Expected |
| --- | --- |
| PR head (diverged base) | Exact checkout; source/target identities and draft state; only PR changes from merge base, not target-only changes. |
| PR merge checkout | Ordered base/head parents match; exact tested merge SHA and base-to-merge paths. |
| PR merge with swapped or wrong parent identity; unrelated checkout | Reject before product execution. |
| Push with rename and deletion | Both rename paths and deleted file appear; correct before/after comparison. |
| Push with zero/missing/non-ancestor before; valid checkout | Unavailable comparison, never empty paths. |
| Optional change entries | Actual additions/deletions (including both rename sides), regular modifications, executable mode changes, symlinks and gitlinks preserve status and both modes; paths agree with the same comparison. Empty and unavailable comparisons stay distinct, including optional Draft feedback. CLI and Python agree; path-only default stays unchanged. |
| Empty commit push | Verified empty changed paths. |
| Strict regular first-parent gate (Runtime/Remote common behavior) | Explicitly request `regular_first_parent=True` with change entries. Actual exact first-parent PR merge or push with a nonempty comparison containing only regular non-executable A/M entries is eligible; preserve all source evidence. Diverged PR head (target differs from merge base), stale/multi-commit push, empty/unavailable, deletion, rename, mode/type change and gitlink are ineligible with explicit reasons. Regular source or manual Markdown paths may be eligible as Git evidence: consumer-owned path allowlists and profile/request rules are still required. CLI and Python agree, invalid option combinations reject before execution. Original default and optional entry output remain unchanged. |
| Manual branch dispatch | Exact source identity; unavailable comparison. |
| Invalid repository ID, branch, event or push after | Reject; no product process. |
| Draft synchronize with a later Markdown-only commit on top of existing software changes (P10) | Complete paths still include the software change; explicitly requested additional comparison includes only the latest Markdown path. Ready request is rejected; missing previous commit or different draft action leaves additional paths unavailable. No product classification or acceptance. |
| Actual depth-one clone of the merge commit | Ordered parent headers establish exact identity; missing base tree yields unavailable comparison rather than identity rejection. |
| Tracked gitlink pin changes with diff.ignoreSubmodules=all | Exact dependency path still selected. |
| Hosted CLI with real event JSON and expected GitHub environment | Same exact path and identity results as the installed Python action; invalid context exits nonzero. No output file or product process. |

### Strict PR merge input for the CBPF owner

Use real diverged Git histories and the installed shared planner, with `require_pr_merge=True`. Compare against the existing CBPF policy at `eef5711ca9c4fbabf509f3fd089042575a4735ad`. Verify exact merge output equals the default planner's evidence, head-only and swapped parents reject before Draft feedback, CLI parity, and push/manual compatibility. A representative consumer-side decision selects available incremental paths for Draft synchronize, otherwise complete paths; `.md` paths alone (including an empty diff) do not require software, whereas code, both sides of renames and deletions do. Unavailable complete PR paths without available requested incremental evidence must reject; unavailable push and manual dispatch retain full work. Verify the decision against independently specified cases without implementing product policy in the reference or starting any product process. This tests change-policy inputs, not production CBPF adoption.

These cases cover the source/changed-path portion of CI-01 and CI-03 only. They do not prove route eligibility, branch-local scope, documentation-only exclusion or product selection. Keep the existing scenario and output verification unchanged.

## Module ownership selection

Implementation: [test_changes.py — ModulePlanningTests](verification/test_changes.py).

Use the installed minimal consumer inventory without changing the reference files. The installed CI planner must return these independent selections:

| Paths | Selected modules | Reason |
| --- | --- | --- |
| None | branch-cleanup, ci, merge-policy, release, run-evidence | FULL_REQUESTED |
| Empty | None | MODULE_UNCHANGED for every owner |
| modules/release/src/cad_reference_release/snapshot.py | release only | MODULE_CHANGED |
| .github/workflows/ci.yml | ci, run-evidence | WATCH_MATCH |
| ci.yml | All five | UNOWNED_CHANGE |
| Both release source and CI workflow | ci, release, run-evidence | Union of the direct and watch selections |

Check the exact plan and all excluded reasons and assert no dependency setup or product process. Invalid paths are rejected. The independent standalone host test also checks verified empty changed paths with the actual installed library and tool entrypoints; no host-result directory is created and the sole owner has ROOT_UNCHANGED.

### Direct watch ownership for CBPF Remote

Use the installed `items.discover_modules` and `items.matching_modules` functions with a disposable root containing the exact three module declarations from CBPF Remote revision `1af28dbe9619e48317f3bb0a771f774ce1a91bad`. Check direct matches for implicit module paths, Rust source/tests, gitlink dependency, toolchain/CI files, build environment, documentation, unknown and case-different paths; check multiple matches in declaration order with an additional overlapping watch. Reject malformed relative paths. Verify the common affected selector still expands full-impact and unowned paths rather than changing semantics. The owner can consume direct matches and its own task metadata without assuming a full-impact watch means every owner matched. No product process, environment setup or task-policy migration.

## Required and requested host scope

Implementation: [test_host_scope.py](../../../_local_root/modules/ci/tests/test_host_scope.py).

Use the installed planner with the aggregate fixture and with its standalone minimal consumer. The actual fixture ci.yml declarations enable ordinary host checks for lib and tool and disable them for minimal (explicit Jobs) and CAD (model work). Existing explicit test actions are not changed.

| Case | Expected ordinary host checks |
| --- | --- |
| Full, including empty changed paths | lib, tool |
| Affected, library source change | lib |
| Affected, verified empty comparison | None |
| Affected, unavailable or shared path | lib, tool |
| Affected library change, tool request bound to source branch | lib required, tool added |
| Same change, stale or unbound tool request | lib only |
| Full, tool build.yml requests build only | lib and tool required; request cannot suppress tool |
| Explicit Job-only standalone | None, regardless of requested Job |
| Missing/non-boolean host declaration or missing enabled tests | Reject before product execution |

Use a disposable copy of the actual consumer configuration for variants; retain installed import origin and assert no dependency setup or product process. Check exact required/effective flags, request statuses and reasons independently. This is read-only planning; no hosted route authorization or actual hosted scope execution is claimed.

## Integrated consumer planning

Implementation: [test_consumer_plan.py — ConsumerPlanAcceptance](verification/test_consumer_plan.py).

Copy the actual aggregate fixture configuration, product roots and installed shared modules to a disposable Git checkout. Commit an initial state and a library-only source change, then make a real two-parent merge. Use the installed full-snapshot CI entrypoint and merge-policy module. Patch only the external product test and dependency setup boundaries.

| Case | Expected |
| --- | --- |
| Temporary Draft PR issue to dev or exp | Affected scope; library host check only; no unrelated modules; retain complete source change evidence |
| Product path explicitly watched by a module | That module and the affected product, not unrelated modules. |
| Known self-impact module test-only change | Only matching module checks; no required ordinary host checks; complete comparison preserved. |
| Mixed product and module test change | Union of the product and module checks, with both path reasons. |
| Shared module source/config or full-impact module test change | Conservative product impact; existing module owner/full-impact selection. |
| Unknown path, including an unclassified Markdown file | Both planners expand conservatively; no universal documentation exclusion. |
| Standalone declared product subroot | Only the standalone host check, unless a module explicitly watches the path. |
| Same PR Ready | Full scope; library and tool host checks, all shared modules |
| Permanent promotion dev to main, including Draft | Full scope; never affected just because it is a Draft |
| Permanent push or manual dispatch | Full scope |
| Temporary Draft with unavailable comparison | Affected scope with all enabled owners and all modules, not empty |
| EXP to MAIN, foreign repository or unknown source | Reject the route before reading product configuration; no dependency setup or product process |
| Reference-local issue to main | Allowed only by explicit reference-local route policy |
| Dirty configuration or unsupported declared branch roles | Reject the composed plan |
| Hosted CLI | Same composed result for a valid event; invalid route exits nonzero and emits no plan |
| Configuration identity | Exact root, declared project ci/build files and all shared module ci/pyproject files, including excluded owners; independently calculate SHA-256 from Git bytes. |
| Hidden or incomplete configuration | Reject ignored/untracked extra module metadata, ignored/untracked required project config, missing tracked module config and modified config hidden from Git status. |
| Event ref binding | Two distinct PR numbers/refs with identical compared commits cannot reuse the same retained consumer plan. |
| Runtime identity | Compare the actual interpreter implementation, version, cache tag, platform and machine with the retained plan and setup/result evidence. A changed observed runtime rejects before setup; simulated runtime change during a selected process prevents completion. This does not prove a locked environment. |
| Execution inputs in the retained plan | Exact ordered selected owner paths, shared dependency request and prerequisites derived from module pyproject.toml; focused module/library/empty selection and full selection use independent expected values. Dependency declarations must be valid; no dependency installation during planning. |
| CLI plan handoff | Default stdout unchanged; optional fresh external plan file is byte-bound by the digest. Existing/inside-checkout output and invalid context reject without overwriting or writing a plan. |
| Retained plan verification | Unchanged source/event/config reproduces the same canonical digest; altered selection or request with unchanged or recalculated digest fails; a different checkout or event fails. |

The tests use the exact committed source SHA and compare the selected and excluded IDs and scope reasons. Compare the configuration mapping with independently enumerated fixture paths and Git blob bytes; compute the canonical JSON digest independently. Use real Git index flags and ignored files to exercise cases where ordinary status alone is insufficient. The full-snapshot plan is read-only, not evidence that tests passed or that a merge is authorized. Do not enable actual hosted execution in this slice.

## PR policy verification

Implementation: [test_consumer_plan.py — ConsumerPlanAcceptance](verification/test_consumer_plan.py).

Using the actual installed consumer planner and disposable Git histories, retain the candidate plan and call `verify_consumer_policy` with independently supplied event identity. No provisioning or product process may start.

| Case | Expected |
| --- | --- |
| Ordinary product change, exact PR target | Verified policy paths and target SHA bound to the retained plan digest. |
| Branch-matched build.yml request differs | Allowed; required selection cannot be removed. |
| Candidate host_tests disabled or configured test root changed | Candidate can be planned; policy gate rejects. |
| Candidate removes declared project or adds/removes shared module | Reject even if the remaining candidate inventory is internally valid. |
| Module watch/impact or pyproject changed | Reject changed durable policy. |
| Divergent target policy with head checkout | Reject even when the candidate agrees with the older merge base. |
| Exact synthetic merge checkout | Compare with event target, not head or merge base. |
| Missing target object or modified retained PR plan | Reject; no product process. PR review rejects non-PR events. |

The same `review_consumer_policy` action (Python and hosted-context CLI) reports the complete sorted union of declared durable paths with regular blob IDs and modes, not file contents. Independently obtain expected blob IDs and modes from Git. Verify unchanged metadata, ordinary build-only requests, multiple modified files, additions and removals, and removal or relocation of a declared project/module root even when the previous files remain tracked. Missing/invalid target root or required target metadata rejects review. A changed review is successful inspection only: the existing execution gate still rejects it. A modified retained plan or mismatched event cannot be reviewed. Assert no setup/process or output-file creation.

The pilot compares committed metadata, not arbitrary test contents. Changes to trusted workflow implementation and approval of durable PR policy changes require separate design and verification.

### Isolated approved-policy handoff

The Python-only pilot receives an independently approved digest of the complete policy review from a trusted fixture caller; it does not obtain or establish GitHub approval. Use real committed policy changes and independently hash canonical JSON (sorted keys, compact separators, UTF-8). Require a Ready full-scope PR and an actual policy change. Verify exact approval permits execution, retains the digest in policy.json, and permits independent completed-result verification only with the same approval. Missing, malformed, stale (different head, target or plan), unnecessary (unchanged policy), Draft and permanent-event approvals reject before dependency setup, process or output. Existing CLI and unchanged-policy behavior remain unchanged. The production actor and permissions source is outside this pilot.

## Isolated consumer execution

Implementation: [test_consumer_execution.py — ConsumerExecutionAcceptance](verification/test_consumer_execution.py), using [shared disposable fixture setup](verification/consumer_fixture.py).

Use the installed top-level `run_consumer` entrypoint on the same real aggregate Git fixture as planning. Supply the retained plan and independently supplied event identity. Use a fresh external output directory.

| Case | Expected |
| --- | --- |
| Permanent branch events | Full retained scope on main/dev/exp for push and manual dispatch, including missing/empty comparison and stale requests. Permanent policy receipt binds exact source, has null target and explicit basis. Actual host subprocesses and controlled module/setup boundaries; verify result with the same event, reject reuse across events/refs and invalid routes before setup. PR changed-policy rejection remains intact. |
| Focused library change | Real library unittest subprocess passes; no other processes or module setup; excluded receipts retained. |
| Focused failing library source | Real unittest exit failure, failed receipt and aggregate failure. |
| Focused module-test change | Execute only that actual module's tests, with module source and checkout root. |
| Ready PR with branch-bound build-only request | All required modules and both host checks execute; no reselect from build.yml. Mock only process/setup boundaries to verify exact call order and owner paths. |
| Rust profile and runner selection (CI-02/05/07, P15/P16/P22) | Installed common profile helper with exact representative normalized Runtime and Forge Remote declarations. Ordinary and explicitly requested profiles, required extended (reject overrides), differing Windows secondary profiles, Linux primary, Windows/macOS secondary matrix in declaration order, directly requested secondary profile, absent target and unsupported/mismatched runner. Mock only host OS observation; assert no process or dependency setup. Invalid selected names, platform lists and missing secondary declarations reject. Resolve the actual pinned representative action graphs for ordinary, extended and secondary profiles; compare exact dependency-first request order, including Remote's late validation/package sequence. Shared prerequisites appear once; invalid excluded graph or unknown action rejects. The original declaration-priority dependency ordering remains unchanged. The pinned profile inventory also covers every declared profile in the two inspected product revisions (45 Runtime and 35 Remote). The test data retains only the original profile/action fields consumed by common planning and a separate literal expected action order for each profile derived from the product's existing request-first prerequisite traversal. Compare every profile's actions and additional runner labels; verify direct secondary dispatch and observed host selection for all declared cross-platform profiles. No live product source lookup or competing planner is used during acceptance. No product action execution or actual cross-platform build. |
| Action-scoped Rust runner inputs (CI-07/08/10/12) | Installed runner helper with representative pinned Runtime and Forge Remote action and runner declarations. Resolve diagnostics, ordinary fast, desktop/runtime and package-selected inputs; compare exact ordered cache/workspace/package/artifact values and independently calculated legacy SHA-256. Same bytes and configuration produce the same key; changed bytes or input order change it. Missing/escaping/symlink inputs, invalid selected actions and unknown group actions reject. No product process, package installation, cache restore or output writes. Verify the optional shared cache from the existing Runtime/Remote declarations: inactive actions return empty without reading files; active groups retain the exact legacy key/path pair, independent of profile or unrelated actions. Runtime hashes its declared identity file and Remote uses its declared revision/toolchain strings. Changed identity values or file bytes change the key; unrelated bytes do not. Reject missing/invalid identity fields, unsafe or duplicate paths, overlap with ordinary caches, invalid group/action metadata and missing/escaping/symlink identity files. Owner-specific cache lanes, restoration and lock verification remain separate. |
| Combined Rust planning verification | Resolve existing ordinary/extended profile, platform and exact action order, then feed the actual selected actions directly into the shared runner-input planner. Check Runtime Linux/Windows and Remote Linux/Windows decisions; no subprocess or package setup. This temporary combined verification does not imply product adoption. |
| Dependency order | Installed common helper: representative existing Runtime action prerequisites and catalog model dependencies; selected leaf includes required upstream chain in declaration-priority order; exported model impact expands downstream, verification-only selection does not call downstream expansion. Invalid graph references and cycles are covered by source Unit Tests. Existing fixture retains setup before dependent owners; unchanged execution order and blocking verified. Catalog selection scenarios additionally pass direct IDs, explicit exported-impact seed subset and enabled inventory to the installed common dependency module. Derive expected results from the pinned catalog test cases: local verification only, transitive exported changes, mixed local and exported changes, disabled downstream barrier, explicit disabled selection, declaration order distinct from execution order, invalid seeds and invalid complete graph. No product process or configuration write. Summary check rows retain the independent decision order, not the process completion order. Source Unit Tests separately verify a deliberately reordered dependency chain, transitive blocking and independent continuation. |
| Process watchdog | Plan binds 180 s setup and 120 s check limits; reject altered limits even with recomputed digest. Mock timeout at existing process boundary, verify null exit code, PROCESS_TIMEOUT, failure and independent continuation; setup timeout blocks only dependent owners. Source Unit Test uses a short real subprocess timeout. These are fixture limits, not product budgets. |
| Module test fails or process cannot start | Record actual failure; later independent modules and host checks attempted. |
| Shared dependency setup fails | Only branch-cleanup and CI (declared PyYAML dependency) blocked; merge-policy, release, run-evidence and both host checks attempted; aggregate failure. |
| Empty verified comparison | No setup/process calls, all exclusions retained, selected count zero. |
| Separate CLI planning and execution | Invoke installed reference with an external cwd, absolute trusted PYTHONPATH and Python -P; candidate contains tracked shadow modules for CI, merge-policy, YAML and sitecustomize. Read exact retained plan, review unchanged policy and execute the real focused library test. Shadow code must never run during planning/review. |
| Altered execution input | Change path, setup requirements, prerequisite, scheduler or work order and recompute digest; independent verification rejects before process/setup. |
| Altered plan, unauthorized durable policy or existing/inside-checkout output | Reject before setup/process/output mutation. |
| Earlier plan, setup or owner receipt is deleted, altered or replaced by a symlink during a process | Reject completion; no final result. |
| Unexpected output file appears during a process | Reject completion; no final result. |
| Read-only completed-result verification | Independently supplied plan and event, exact receipt byte inventory, setup and per-owner identities and statuses, aggregate and timing verified; valid failed execution is still a consistent record. Missing/extra/symlinked/modified file, mismatched plan or event, invalid receipt state or recalculated inconsistent aggregate reject. No product process or output write. |
| Actual local interruption (POSIX) | Run the installed CLI against a committed library test that signals entry and waits. Terminate the isolated CLI process group after entry, reap the child, retain partial plan/policy/setup evidence, and require absence of a completed summary. Read-only result verification rejects partial output. This is not a GitHub cancellation or process-tree cleanup implementation. |
| Candidate source changes during execution | No completed summary; cannot report successful execution. |
| Hidden index state or ignored files in the isolated checkout | Reject before setup/process/output mutation; a process that introduces them invalidates completion. |
| A selected test file exists but discovers no tests | Existing unittest invocation reports failure; no successful summary. |
| Hosted CLI | Use real event JSON and environment and a retained plan. Actual focused success/failure exits match retained outcomes; invalid event, missing/conflicting arguments, altered or invalid plan reject before output. |

Independently read the retained plan, policy receipt, setup result, per-owner receipts and summary; check exact plan/source/target identities, selected and skipped IDs, exit codes, timing fields and aggregate status. Run the real focused checks separately from the ordered process mocks. The independent acceptance driver retains the actual successful focused library execution directory and a small source/reference identity record as a current-run artifact; do not copy mock results or expected values into that artifact. No new hosted workflow, publication or live cancellation claim.

### Single hosted consumer invocation

Run the installed reference's `--consumer --output <external-directory>` CLI from the same external trusted invocation used in the separate plan-file handoff. No request file is needed; the executor retains the verified plan before running any selected process. Use a disposable Git history with an unchanged-policy Draft and a real focused library test: compare the retained plan independently, verify success and failure exit status, and verify completed results through the existing independent verifier. Changed durable PR policy, invalid event context, existing output and conflicting CLI arguments must reject without creating or replacing results. Keep the existing separate plan/review/execute/verify interfaces. This is a workflow integration entrypoint only; it does not make candidate code or a candidate-controlled workflow trusted and does not activate a GitHub consumer workflow.

## Acceptance and timing
Baseline runs the four finite scenarios on one runner (four Jobs, seven task receipts, six selected tasks). Measure installation separately from scenario planning, execution and verification. Retain the actual receipts and suite timing. Keep asynchronous LOG and repository-local tests separate. No reference release, product adoption or performance claim until the exact candidate has passed.

Independent verification also executes the exact same resolved Job plan three times with success, failure and success input, checking unchanged plan digest, actual process exit codes and restoration of the previous environment. This proves that behavior is independent of task identity and does not leak between Scenarios.
