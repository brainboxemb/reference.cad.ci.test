# Independent acceptance infrastructure

This directory owns the test repository's local orchestration, acceptance checks and selections. It is not supplied by the reference snapshot. The workflow resolves the reference branch once at run start (default main; explicit branch override via workflow_dispatch). All acceptance checks share one runner, one Python installation and one exact reference checkout. Snapshot installation, host planning, execution, verification and evidence collection run through the local CI entrypoint. A disposable local worktree isolates the policy snapshot selection; no intermediate artifacts are transferred between runners. The independent completion workflow and Pages publication remain separate. A new run can resolve a newer branch head. The reference-local root is never copied into the test repository.

Product fixtures live under `roots/`. The tested consumer configuration is the repository-root ci.yml. The branch-based candidate uses unpublished version 0.0.0 in isolated runner directories, not a released consumer dependency. Historical run-evidence fixtures deliberately refer to fixed observed runs and artifacts.

Source development targets main directly through qualified issue PRs. The integrated consumer root configuration remains a test fixture; dev/exp refs are retained for controlled lifecycle tests.

Regular PR Checks and CI Build include the finite scenario suite in the same software execution and retain its receipts. The Scenario CI workflow is manual-only for explicit lifecycle scenarios, including cancellation. The manual workflow keeps its own completed-run evidence and does not add a runner to PR Checks.
