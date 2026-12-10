# Run evidence pilot

Related [reference PR #10](https://github.com/brainboxemb/reference.cad.ci/pull/10). Read-only acceptance against the collector candidate 6d9811a9fb6081a7e3f5a30b1023200c227aa6e1. The fixture uses completed [run 48561022293, attempt 1](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48561022293/attempts/1). Independently observed API metadata: PR #4, target dev, start 13:51:51Z, completed-attempt updated_at 13:52:23Z, four job durations 10, 11, 11, 16 seconds. Expected name 20261210T135151Z_0032s_pr_4_ci_48561022293_a1, wall proxy 32 s, job sum 48 s.

Collect with the test repository's read-only token. Retain the compact structured pilot artifact. Raw GitHub log archive is observed and hashed but not retained yet; this is explicitly incomplete evidence. No external publication, no persistent LOG branch, no automatic collector, no product execution required by this job. Successful checks prove the naming/metadata/observation slice only; failed/cancelled/repeated collection and durable output gates remain open.

First live run 48565843920 failed the PR-name assertion because GitHub updates the PR association to the newer head. The collector correction preserves the run-linked PR number for naming and separates mutable association metadata from the historical event base, which remains unknown without producer evidence. The revised test explicitly checks this behavior.

The second live fixture is failed run 48565843920, attempt 1 (PR #4, 14:16:48Z to completed-attempt updated_at 14:17:17Z, 29 s wall proxy and 53 s observed job sum). Expect a separate directory and four successful jobs plus one failed job. Both raw archives must be observable; no raw bytes are retained. The successful record must remain unchanged.

The current run also emits an independent producer receipt with original event PR head/base, actual checkout/tree and root ci.yml digest. The test compares the fields with its real GitHub event and Git objects. This receipt is retained separately from the historical collector output. It does not claim resolved effective configuration or plan; collector ingestion remains open.
