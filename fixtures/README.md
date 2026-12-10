# Acceptance fixtures

Each fixture has two sibling directories. `root/` represents a consumer product root, with its normal configuration, source and product tests. `test/` contains independent acceptance inputs and fixture-specific verification. The product root does not depend on the acceptance directory. The repository-level `ci.yml` maps project IDs only to the product roots; `_local_root/` owns this repository's CI orchestration and shared integration checks.

| Fixture | Product root | Independent acceptance |
|---|---|---|
| Minimal | [root](minimal/root/README.md) | [test](minimal/test/README.md) |
| Library | [root](lib/root/README.md) | [test](lib/test/README.md) |
| CAD catalog | [root](cad/root/README.md) | [test](cad/test/README.md) |
| Tool | [root](tool/root/README.md) | [test](tool/test/README.md) |

Generated evidence remains outside the fixtures, under the existing build and evidence paths. The minimal fixture enables only the explicit Job task; its deliberate failure is excluded from ordinary host-test discovery.
