# Run evidence pilot

Related [reference PR #10](https://github.com/brainboxemb/reference.cad.ci/pull/10). Read-only acceptance against the collector candidate 6d9811a9fb6081a7e3f5a30b1023200c227aa6e1. The fixture uses completed [run 48561022293, attempt 1](https://github.com/brainboxemb/reference.cad.ci.test/actions/runs/48561022293/attempts/1). Independently observed API metadata: PR #4, target dev, start 13:51:51Z, completed-attempt updated_at 13:52:23Z, four job durations 10, 11, 11, 16 seconds. Expected name 20261210T135151Z_0032s_pr_4_ci_48561022293_a1, wall proxy 32 s, job sum 48 s.

Collect with the test repository's read-only token. Retain the compact structured pilot artifact. Raw GitHub log archive is observed and hashed but not retained yet; this is explicitly incomplete evidence. No external publication, no persistent LOG branch, no automatic collector, no product execution required by this job. Successful checks prove the naming/metadata/observation slice only; failed/cancelled/repeated collection and durable output gates remain open.

First live run 48565843920 failed the PR-name assertion because GitHub updates the PR association to the newer head. The collector correction preserves the run-linked PR number for naming and separates mutable association metadata from the historical event base, which remains unknown without producer evidence. The revised test explicitly checks this behavior.

The second live fixture is failed run 48565843920, attempt 1 (PR #4, 14:16:48Z to completed-attempt updated_at 14:17:17Z, 29 s wall proxy and 53 s observed job sum). Expect a separate directory and four successful jobs plus one failed job. Both raw archives must be observable; no raw bytes are retained. The successful record must remain unchanged.

The current run also emits an independent producer receipt with original event PR head/base, actual checkout/tree and root ci.yml digest. The test compares the fields with its real GitHub event and Git objects. This receipt is retained separately from the historical collector output. It does not claim resolved effective configuration or plan; collector ingestion remains open.

Receipt ingestion: read previous run 48567098093/1, exact artifact 16416505259 and digest sha256:2e635fcccd8cb5ee16d2bf2315f21c2af8f732eae294fd21496b23288a06eb27. Assert producer-reported original PR base, checkout and requested configuration, with independently verified qualification identity still unknown. No persistent writes. Collector revision f7d2cac24751b3830aa86d1db4f504cefc189058.

Actual plan ingestion: collect 48569491099/1 with original event artifact and actual host-plan artifact 16415164043 (digest sha256:4afb4696403c0fcccf7a5c1d0ffa266e4322b05747ae8ec15e6f449ed5f86648). Verify combined run directory contains the actual matrix, six decisions, consumed configuration and monotonic planning duration. Collector a636764401e416d89e2df17283583a121d063d2a. Full repository coverage and actual task results stay incomplete.

Local archive acceptance: append the four previously collected historical records into an isolated bare Git repository, verify each byte, canonical index entries, four commits and exact repeat no-ops. Only the local log ref may exist. No remote publication. Collector 66bc7dd280fd75ddd23ba42d686286470b94b394.

Restricted publication pilot: collect actual GitHub run metadata without producer-controlled text or raw log bytes, verify projection and remote lease append/no-op using a disposable bare remote. The repository's permanent log ref is initialized separately with an empty index; no test job pushes to GitHub. Default-branch completion workflow is proposed separately in PR #6. Collector b4fe1b34e9bcb4b4f3f7269246459998ca855316.

## Historical PR association after integration

CI Build 48586243567 exposed removal of the run-linked PR association after PR #4 was merged. The run IDs, attempt numbers, times, outcomes and original producer receipts remain fixed. Current GitHub association is diagnostic and may disappear; the collector then correctly uses pr_unknown. The independent tests obtain the current association separately from GitHub and assert the corresponding display name and null/non-null diagnostic fields. Original receipt assertions remain unchanged. No reference implementation or evidence schema change.
