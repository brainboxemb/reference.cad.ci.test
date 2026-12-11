# Agent guidance — CI reference tests

This repository defines independent tests and expected CI behavior. The reference repository (`brainboxemb/reference.cad.ci`) owns the shared architecture, policy and implementation. Do not implement a competing CI system here.

## Read before editing

Read [README](README.md), the [Test Plan](docs/dhf/verification/acceptance.md) and the applicable fixture Test Plan. Read the corresponding architecture in the selected reference revision, starting with `docs/dhf/architecture/ci.md`.

## Development rules

- Define the required behavior in the relevant architecture document and the inputs, expected results and verification method in the Test Plan before changing the implementation.
- Use the top-level Python CI entrypoint and separate modules with clear Python interfaces. Standardize common CI behavior across consumer repositories; keep product-specific execution in the owning modules.
- Use existing Python and unittest.mock facilities. Do not add a workflow language, mock framework, task registry or unnecessary configuration. Mock external dependencies, not the CI behavior being verified.
- Keep GitHub Actions responsible for triggers, permissions, environment and concise entrypoint calls. No inline Python or shell programs. Keep LOG and output publication independent.
- Implement only required behavior. Keep short related tests on one runner with one environment setup. Add runners only for a demonstrated performance, platform or isolation requirement.

## Working practice

- Check repository, branch, revision, approved scope and active issues/PRs before editing.
- Work on issue branches targeting MAIN; squash-integrate in-scope changes autonomously after successful exact-candidate PR Checks. The owner has granted standing authorization for this reference/test repository workflow (2026-12-11); no separate merge request is required. Verify permanent MAIN after integration. Do not use DEV or push source directly to MAIN. EXP remains optional for isolated sanity tests. Production consumer policy and privileged changes require their own authorization.
- Run the cheapest reliable tests first, then independent Integration Tests. Use live workflows only to verify behavior that requires them. Preserve accepted evidence and existing data formats unless a migration is approved.
- Continue through related authorized work and verification without stopping after every small change. Aim for approximately 30 minutes of active work when the environment permits. Stop at a genuine blocker, required decision or execution limit; report actual results, revisions, timings and remaining work. Never claim unattended work.
- Use plain engineering English in repository content. Use PR Checks, CI Build, Test Plan, Test Results, Test Report, Unit Tests, Integration Tests and Verification; reserve Qualification for formal qualification.

## Documentation

Keep this file as standing instructions, not a development log. Maintain one current design per subject and one current Test Plan for each test scope. Put decisions, past results and implementation history in issues, change records or Test Reports. Do not duplicate design text in agent files or module guides.

## Reference and fixture rules

- Select the reference branch through `_local_root/ci.yml` or the explicit workflow input (default main). Resolve one exact SHA per run and retain it with the test source SHA. Install that revision in each consumer root. Verify installed bytes and import origin.
- `_local_root/modules/` owns this repository's runner, reference installation and shared verification. Keep source and tests in their owning modules.
- `fixtures/<id>/root/` contains the consumer's configuration, source, product tests and installed reference. `fixtures/<id>/test/` contains independent Scenarios and verification. The consumer must not depend on its sibling test directory or enclosing test repository configuration.
- Root `ci.yml` describes the tested aggregate consumer, not local test orchestration. Do not introduce a consumer task registry.
- Branch acceptance uses unpublished snapshots; product consumers use published versions. No production writes or new write-capable workflows without explicit approval.

## Scenario rules

- A Scenario defines the Job request, mock inputs or consumer behavior, and independently specified expected results. Call the installed top-level Python CI entrypoint. Never pass expected outcomes to the implementation.
- Use `unittest.mock` at real external dependency boundaries. Use ordered `side_effect` responses or exceptions, and verify call counts, arguments and order where relevant. Keep ordered responses deterministic; do not rely on parallel call order.
- Verify actual decisions, outcomes and recorded results, including failure and skip behavior. Keep a small real-process baseline separate from mock tests. Test real GitHub lifecycle events separately when required.
- The [Test Plan](docs/dhf/verification/acceptance.md) defines which tests to run and why; fixture details belong in the fixture Test Plan. Do not repeat reference source Unit Tests or replay historical API runs in routine CI. Verify current LOG results without historical scans, recovery or reporting.
