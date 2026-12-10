# Test Plan — minimal consumer

## Purpose
Prove that a minimal consumer runs the selected reference's CI implementation from its own installed copy. This is not a test of the reference source checkout or of the test repository's own CI.

## Setup
- Select one exact reference revision and assemble its candidate snapshot (0.0.0).
- Install the applicable snapshot files under `fixtures/minimal/root/`; preserve the consumer's own ci.yml and product files.
- Keep the external Scenario definitions in `fixtures/minimal/test/scenarios/`. Use one runner and one Python environment.
- Execute the Job with the consumer root as its configuration and execution root. Do not import CI implementation from the reference checkout or read the enclosing multi-root ci.yml.
- Verify installed file inventory and SHA-256 hashes, actual module import origin, and exact reference/source identity.

## Test cases

| Scenario | Input | Expected |
| --- | --- | --- |
| [success](scenarios/success.yml) | One selected passing test | Success; one successful receipt |
| [failure](scenarios/failure.yml) | One selected failing test | Failure; one failed receipt |
| [skipped](scenarios/skipped.yml) | Two tasks: one passing selected, one failing unselected | Success; one successful receipt and one skipped receipt; no process for the unselected task |
| [parallel](scenarios/parallel.yml) | Three selected tasks: pass, fail, pass | Failure; three receipts with success, failure, success |
| [cancel](scenarios/cancel.yml) | Bounded wait | Separate workflow cancellation; no fabricated completion |

The Scenario YAML files are the exact inputs and expectations. [scenario.py](scenario.py) controls the run and independently verifies Job identity, selected tasks, plan digest, receipts and actual exit status. [test_scenarios.py](verification/test_scenarios.py) verifies the installed consumer roots and finite cases; cancellation planning is checked without waiting. Actual cancellation is a separate lifecycle test.

## Acceptance and timing
Baseline runs the four finite scenarios on one runner (four Jobs, seven task receipts, six selected tasks). Measure installation separately from scenario planning, execution and verification. Retain the actual receipts and suite timing. Keep asynchronous LOG and repository-local tests separate. No reference release, product adoption or performance claim until the exact candidate has passed.
