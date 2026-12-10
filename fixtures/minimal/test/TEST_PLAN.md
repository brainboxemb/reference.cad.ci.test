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

## Test cases

| Scenario | Input | Expected |
| --- | --- | --- |
| [success](scenarios/success.yml) | One selected test; root exit code 0 | Success; one successful receipt |
| [failure](scenarios/failure.yml) | Same selected test; root exit code 1 | Failure; one failed receipt |
| [skipped](scenarios/skipped.yml) | Two operations: primary selected, secondary unselected (mocked failure) | Success; one successful receipt and one skipped receipt; no process for the unselected task |
| [parallel](scenarios/parallel.yml) | Three selected tasks: primary, secondary, primary; mocked codes 0, 1, 0 | Failure; three receipts with success, failure, success |
| [cancel](scenarios/cancel.yml) | Same primary operation, 90-second mocked delay | Separate workflow cancellation; no fabricated completion |

The Scenario YAML files are the exact inputs and expectations. [scenario.py](scenario.py) controls the run and independently verifies Job identity, selected tasks, plan digest, receipts and actual exit status. [test_scenarios.py](verification/test_scenarios.py) verifies the installed consumer roots and finite cases; cancellation planning is checked without waiting. Actual cancellation is a separate lifecycle test.

## Acceptance and timing
Baseline runs the four finite scenarios on one runner (four Jobs, seven task receipts, six selected tasks). Measure installation separately from scenario planning, execution and verification. Retain the actual receipts and suite timing. Keep asynchronous LOG and repository-local tests separate. No reference release, product adoption or performance claim until the exact candidate has passed.

Independent verification also executes the exact same resolved Job plan three times with success, failure and success input, checking unchanged plan digest, actual process exit codes and restoration of the previous environment. This proves that behavior is independent of task identity and does not leak between Scenarios.
