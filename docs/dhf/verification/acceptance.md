# Independent acceptance plan

Reference candidate: [75b5e7ed04e2d9874f6be4bd336791ce31b20788](https://github.com/brainboxemb/reference.cad.ci/tree/75b5e7ed04e2d9874f6be4bd336791ce31b20788), version 0.0.0 (unpublished test identity, not a release). The read-only workflow assembles a snapshot from this exact source, copies the explicit selection into its disposable checkout and executes acceptance tests against the local copies. The candidate checkout is bootstrap assembly input only. After the first release, the normal update workflow must consume the published archive instead.

| Gate | Expected behavior | Initial status |
|---|---|---|
| A01 | Allowed branch pairs and exact strategies | Candidate unit checks |
| A02 | Denied exp→main, unknown and generated refs | Candidate unit checks |
| A03 | Cleanup pure eligibility, fork and open PR protection | Candidate unit checks |
| A04 | Recreated/newer branch retained, exact-head deletion, pagination | NOT VERIFIED |
| A05 | Draft/Ready/Permanent, exact SHA, authorization, failed check | NOT VERIFIED |
| A06 | Live squash, permanent merge and conflict recovery | NOT VERIFIED |
| A07 | Live automatic and manual cleanup, repeated sweeps | NOT VERIFIED |
| A08 | MAIN/TEST/DEV/EXP evidence and independent publication | NOT VERIFIED |
| A09 | Hugo desktop/mobile light/dark, routes, links and failure isolation | NOT VERIFIED |
| A10 | Performance and release/pin behavior | NOT VERIFIED |

The independent policy tests exercise A01–A03. The snapshot acceptance checks separately verify complete membership, installed version, hashes, byte identity, preservation of tracked local files, and repeated installation. This candidate run is not evidence of live GitHub merge, cleanup, release or update PR behavior. Record exact workflow source and candidate revision with outcomes. No write-capable test is enabled.

## Branch-based acceptance

The owner selected DEV as default and arbitrary explicit reference branches for candidate qualification. The test-local configuration and dispatcher resolve the requested branch once, retain its SHA as a workflow artifact, and supply that exact SHA to every dependent job. The source branch can advance without changing an in-progress run. Product consumers remain on released snapshots. The earlier fixed SHA above identifies historical evidence only.

## Lightweight source development

Owner decision 2026-12-10: both reference repositories use issue-to-main PR development. The normal reference selection is main. During initial MAIN initialization only, this PR qualifies the reference PR #14 branch explicitly; remove the temporary PR override after reference MAIN is integrated, then qualify the default main selection before merging this test PR. The integrated consumer branch policy remains unchanged. Historical DEV evidence remains valid for its exact revision.

Requalify the exact test candidate after PR retargeting. Reference branch resolution and all dependent acceptance checks must run on the new candidate; prior DEV-based results do not authorize a changed MAIN candidate.

## Engineering terminology

PR Checks and CI Build identify execution types. Unit Tests, Integration Tests and Verification identify the tests being performed. Use Test Plan, Test Results and Test Report for records. Preserve historical run and artifact identities; CI remains the stable workflow identifier.

Reference MAIN integration completed: reference PR #14 merged to 5ed98abb6ad9e60608e4530b4168f2c8f0174c53 after successful PR Checks 48585300615 and Integration Tests 48585374620. The temporary initial branch override is removed. Default MAIN acceptance is required before this test PR merges.

## Single-runner performance baseline

Scope: consolidate the regular CI of the independent acceptance repository on the existing issue #9 candidate. Retain all snapshot, policy, host-plan, per-project, historical evidence and integrated site checks. Use one reference checkout, one Python setup, one runner, no intra-run artifact downloads, and a local software entrypoint. Separate snapshot selections still require isolated consumer roots; use a local disposable worktree, not a second runner. Preserve artifact names and historical run fixtures. Measure the exact candidate workflow wall time and software stage durations; do not activate durable LOG writes or change consumer CI as part of this work. Acceptance requires successful PR Checks and comparison with the previous exact candidate run (48599726365).

Observed comparison for the initial single-runner candidate: CI run [48602547546](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48602547546), fixture `7265896b5c94c9c150ed7acc7300ef6119ea7843`, reference `756d696219298e7824bc400bca5c4f73794b6178`, passed 50 unittest checks and retained ten artifacts. First-to-last job log span decreased from 44.384 s to 33.417 s; summed job log spans decreased from 76.035 s to 33.417 s. These exclude workflow queue time. Local acceptance duration was 18.728 s, including 15.944 s for historical run evidence. Separate Scenario CI run 48602547679 passed with a 7.634 s job log span. The next candidate removes this extra PR runner by executing the finite scenario suite within regular CI; manual-only Scenario CI retains explicit lifecycle behavior and its independent LOG collection. The regular CI scenario receipts remain artifacts; the existing LOG collector ingests Job-specific results from manual Scenario CI only. Historical evidence and artifact naming remain unchanged. No durable LOG activation is included.

## Fixture ownership boundary

Owner decision 2026-12-10: use `fixtures/<id>/root/` for the consumer product and `fixtures/<id>/test/` for independent fixture scenarios and verification. Repository-local orchestration remains in `_local_root/`. Move all four fixture roots, update declared project paths, move the minimal scenario driver and verification, and verify exact project identities, separation and unchanged project selection. Preserve historical run identities, output paths and one-runner execution. No reference implementation or production repository changes are required.

Fixture migration passed [PR Checks 48605698972](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48605698972), source `8b3f541debe83433fb153eb36b5ea5c47bbc9ca3`, reference `756d696219298e7824bc400bca5c4f73794b6178`. All six measured stages passed; one runner, finite suite 0.364 s, acceptance entrypoint 20.003 s. Reference PR #18 is now squash-integrated into MAIN at `0053545d9536c62bce3da9fa986749ededc67331`. Remove the temporary candidate override and qualify the default MAIN selection before integrating the test repository. Run the existing fixture-specific scenario verification explicitly, including the cancellation plan without waiting. The completed-run collector remains read-only; no durable LOG activation is included.

## Historical evidence performance (issue #18)

The local recovery acceptance raised historical evidence overhead. Baseline PR Checks 48616590657: 51.031 s driver, 46.321 s evidence stage, 70.503 s runner-log span. Final PR Checks against reference MAIN 48617014486: 58.779 s driver, 54.364 s evidence stage, 79.084 s runner-log span. Both use a single runner. Overlap the eight independent historical collector invocations with at most four local workers; the two observations sharing `log/` remain ordered. All collectors must complete successfully before dependent tests run. Preserve every output path, exact run/attempt identity, verification and live API request; no extra runner or environment setup. Keep recovery and dependent verification sequential. Measure collector wall time and complete evidence-stage time on the same reference MAIN. Do not retain the change unless all checks pass and timing shows a benefit.

Parallel collector PR #19 passed 48617570635 and merged at `2e7691f0cb39d915d13259766499747bb59dd8ee`. The measured collector group was 5.012 s; full evidence stage 34.411 s, driver 38.728 s and runner-log span 68.243 s. MAIN CI 48626907256 passed (collector group 5.918 s, evidence stage 33.655 s, driver 37.249 s, runner-log span 54.815 s). The serial MAIN comparison was 37.085 s evidence stage, 41.466 s driver and 58.467 s runner span; serial PR sample 54.364 s evidence stage. These are individual samples, not controlled repeated benchmarks. All tests, outputs and single-runner architecture retained.

## Consumer root correction (issue #31)

The fixture's [Test Plan](../../../fixtures/minimal/test/TEST_PLAN.md) is the authoritative minimal test entrypoint. Local infrastructure is organized under _local_root/modules/ci and _local_root/modules/run-evidence. Reference files are installed in each fixture root, preserving consumer ci.yml. Standalone Jobs execute against that root only. The aggregate multi-root and installed-distribution checks remain separate. Existing acceptance history above refers to historical paths. Candidate reference PR #37 is required for standalone Job support; no MAIN integration until exact checks pass.
