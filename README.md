# CAD CI Reference — Test Repository

Independent branch-based qualification of [reference.cad.ci](https://github.com/brainboxemb/reference.cad.ci). Default reference target: MAIN. The workflow resolves the selected branch once per run and records the exact SHA. Production consumers use published snapshots, not branch heads.

- [Independent local infrastructure](_local_root/README.md)
- [Acceptance fixtures](fixtures/README.md)
- [Acceptance plan](docs/dhf/verification/acceptance.md)
- [Agent instructions](AGENTS.md)

Read-only candidate acceptance; live merge, cleanup, durable output publication and official release installation are not yet qualified. Never publish to reference or product repositories.

This repository uses issue-to-main PR development; dev/exp are optional test refs.
