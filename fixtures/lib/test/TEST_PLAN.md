# Test Plan — hosted standalone library consumer

## Objective

Verify actual GitHub EXP push events execute the existing installed CI entrypoint against the exact standalone library fixture. See [reference issue #38](https://github.com/brainboxemb/reference.cad.ci/issues/38). This controlled read-only trial does not qualify arbitrary PR execution, GitHub approval, hosted cancellation, the distributed workflow template or production adoption.

## Trial inputs

Use the existing test repository EXP ref (preserve its history; do not modify MAIN or DEV). Project files are the exact bytes from `fixtures/lib/root/`; place them at the repository root. Add a tracked `modules/README.md` to represent an empty shared-module inventory, and copy the [trial workflow](hosted/ci.yml) to `.github/workflows/ci.yml`. No local test runner or additional product configuration belongs inside the consumer checkout. Pin the already independently verified reference revision in the workflow. Use actual push event inputs, complete history, no persisted credentials, one runner, external installed runtime and external result directory.

## Cases

| Case | Expected results |
| --- | --- |
| Passing fixture push | Real GitHub event and exact checkout; full permanent scope; one selected `project:default:host-tests`; no modules/dependency installation; both library tests pass; workflow success; completed result verified and retained. |
| Product-only failure push | Temporarily change area multiplication to addition; exact new event/checkout; same selected owner; real nonzero test/CI exit, workflow failure; completed failure result independently verified and retained. |
| Restore fixture push | Restore the original product bytes; exact new event; same full scope; workflow success. |

## Verification

Inspect actual workflow status and CLI log, retained plan and per-owner results, source/ref/repository identity, permanent policy receipt, exact reference checkout and result consistency. Recompute the plan in a separate read-only invocation and use the existing result verifier. An independent fixture verification program, checked out at an exact revision outside the consumer, also derives the expected outcome from the two permitted product source variants, checks the remaining fixture bytes, derives Git push comparison from actual Git history, and checks the exact selection, policy, setup, owner result and aggregate. It retains a separate verification record with run/attempt, reference, consumer and verification source identities. An ordinary product test failure must not prevent retention or verification of completed evidence, and must not become a successful workflow. Record run IDs, exact source/reference SHA and measured duration in issue #33. No expected result is passed to CI.
