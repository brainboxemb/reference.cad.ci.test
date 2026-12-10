# Multi-root acceptance fixture

Related: [reference issue #7](https://github.com/brainboxemb/reference.cad.ci/issues/7). This is an acceptance fixture, not a second CI implementation.

| Root | Profile | Fixture |
|---|---|---|
| fixtures/lib/root/ | Library | Small Python API and unit tests |
| fixtures/cad/root/ | Catalog | Existing CBPF Simple Box source and independent expected geometry |
| fixtures/tool/root/ | Tool | Small command-line program and unit test |

Root ci.yml owns repository policy and project locations. Common modules and workflows remain at repository root; local ci.yml/build.yml own product paths and selection. Local build.yml selects tasks without enumerating model files.

Independent read-only qualification assembles an unpublished snapshot of the exact CI planner revision 98acb2e7ba07c9ee312e6fb51c2b6afb3e1d9a93 using the release bootstrap at 75b5e7ed04e2d9874f6be4bd336791ce31b20788. It installs the CI module in the local checkout, verifies exact bytes, checks real root selection and emits the host-check matrix. The downstream project jobs install the same archive, run the common host-test entrypoint and retain isolated evidence under build/test/<project>/. No hard-coded project job inventory; fail-fast is disabled. Roots without host tests are explicitly reported by the planner. The separate snapshot-policy acceptance job remains unchanged.

The CAD source and model-local configuration are copied from [catalog revision c84f7152d39608023019e0d05da7123adce89500](https://github.com/brainboxemb/2026-011-04.cad.cbpf.catalog/tree/c84f7152d39608023019e0d05da7123adce89500/models/simple_box). Only metadata and source presence are checked here; engine execution, tool builds, durable build output and multi-root Hugo/publication remain unqualified. Version 0.0.0 is a non-publication candidate identity, not a release.

Planning evidence pilot: the actual host-check matrix is emitted with producer configuration subset, decision reasons, plan digest, source identity and monotonic planning time. The independent fixture checks the retained full plan and focused/shared selection. Artifact is attempt-named; collector ingestion and general qualification are not yet implemented.

Current branch-based fixture layout: product roots are grouped in `fixtures/<id>/root/`, fixture-specific independent acceptance in sibling `test/` directories, and shared CI orchestration and source selection in `_local_root/`. Every job uses the one resolved reference SHA. The old fixed revisions above are historical pilot evidence, not current configuration. The CAD engine dependency is not validated; no CAD execution claimed.

The test repository uses lightweight issue-to-main development. Project IDs, consumer integrated branch policy and output identities remain unchanged by the fixture path migration.
