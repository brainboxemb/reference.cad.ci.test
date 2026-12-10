# CAD CI Reference — Test Repository

Independent branch-based qualification of [reference.cad.ci](https://github.com/brainboxemb/reference.cad.ci). Default reference target: MAIN. The workflow resolves the selected branch once per run and records the exact SHA. Production consumers use published snapshots, not branch heads.

- [Independent local infrastructure](_local_root/README.md)
- [Acceptance fixtures](fixtures/README.md)
- [Minimal consumer Test Plan](fixtures/minimal/test/TEST_PLAN.md)
- [Acceptance plan](docs/dhf/verification/acceptance.md)
- [Agent instructions](AGENTS.md)

Candidate acceptance remains read-only. The trusted default-branch LOG workflow publishes only GitHub-observed metadata to this repository's [LOG branch](https://github.com/brainboxemb/reference.cad.ci.test/tree/log). Own CI records use `_local_root/`; standalone minimal Scenario records use `fixtures/minimal/`. Detailed producer diagnostics remain Actions artifacts. Live merge, cleanup, other durable outputs and official release installation are not yet qualified. Never publish to reference or product repositories.

This repository uses issue-to-main PR development; dev/exp are optional test refs.
