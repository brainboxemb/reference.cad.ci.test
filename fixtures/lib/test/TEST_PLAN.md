# Test Plan — hosted standalone library consumer

## Objective

Verify actual GitHub EXP push events execute the existing installed CI entrypoint against the exact standalone library fixture. See [reference issue #38](https://github.com/brainboxemb/reference.cad.ci/issues/38). This controlled read-only trial does not qualify arbitrary PR execution, GitHub approval, hosted cancellation, the distributed workflow template or production adoption.

## Trial inputs

Use the existing test repository EXP ref (preserve its history; do not modify MAIN or DEV). Project files are the exact bytes from `fixtures/lib/root/`; place them at the repository root. Add a tracked `modules/README.md` to represent an empty shared-module inventory, and copy the [trial workflow](hosted/ci.yml) to `.github/workflows/ci.yml`. No local test runner or additional product configuration belongs inside the consumer checkout. Pin the already independently verified reference revision in the workflow. Use actual push event inputs, complete history, no persisted credentials, one runner, external installed runtime and external result directory.

## Reproduce the EXP baseline

Prepare the complete standalone tree locally from a committed test repository revision. The preparation action copies only the tracked library fixture files, the empty shared-module marker and the maintained workflow template; it replaces the two explicit SHA pins with the supplied reference and verification revisions. The verification revision must be the exact source revision from which the fixture and verifier are taken. The output must be a new directory outside the control checkout. No Git reference is changed and no network request is made.

From a clean test repository checkout, with a known verified reference revision:

```text
python fixtures/lib/test/hosted/prepare.py --reference-sha <reference SHA> --output <new directory outside checkout>
```

Record the generated file inventory and the source/verification SHA. Inspect the complete tree before applying it as a new fast-forward commit on the existing EXP ref; never force-push. A successful preparation does not authorize a push or establish hosted acceptance. The maintained template contains the pins of the original evidence; they are not permanent dependencies after preparation. Cancellation is a separate trial using the same baseline.

The routine Scenario suite verifies preparation on a disposable Git repository, including exact committed bytes, deterministic pin replacement, rejection of dirty fixture inputs, existing/inside output and invalid reference SHA. It never pushes to EXP. A separate preparation check runs the same CLI on the actual independent acceptance checkout before fixture installation and records the Git blob identities of the prepared tree. The controlled hosted verification compares the complete committed consumer inventory, exact product bytes (or the permitted intentional failure), empty shared-module marker and exact workflow bytes with both pins replaced. This permits an independent comparison of the prepared tree with the actual EXP commit. The ordinary Scenario suite remains read-only.

## Cases

| Case | Expected results |
| --- | --- |
| Passing fixture push | Real GitHub event and exact checkout; full permanent scope; one selected `project:default:host-tests`; no modules/dependency installation; both library tests pass; workflow success; completed result verified and retained. |
| Product-only failure push | Temporarily change area multiplication to addition; exact new event/checkout; same selected owner; real nonzero test/CI exit, workflow failure; completed failure result independently verified and retained. |
| Restore fixture push | Restore the original product bytes; exact new event; same full scope; workflow success. |

## Verification

Inspect actual workflow status and CLI log, retained plan and per-owner results, source/ref/repository identity, permanent policy receipt, exact reference checkout and result consistency. Recompute the plan in a separate read-only invocation and use the existing result verifier. An independent fixture verification program, checked out at an exact revision outside the consumer, also derives the expected outcome from the two permitted product source variants, checks the remaining fixture bytes, derives Git push comparison from actual Git history, and checks the exact selection, policy, setup, owner result and aggregate. It retains a separate verification record with run/attempt, reference, consumer and verification source identities. An ordinary product test failure must not prevent retention or verification of completed evidence, and must not become a successful workflow. Record run IDs, exact source/reference SHA and measured duration in issue #33. No expected result is passed to CI.
