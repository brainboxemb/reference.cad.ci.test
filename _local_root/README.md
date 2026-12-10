# Independent acceptance infrastructure

Repository-local software belongs to modules, separate from consumer fixtures.

| Module | Responsibility |
| --- | --- |
| [CI](modules/ci/README.md) | Reference selection, installation, one-runner acceptance and configuration/consumer checks |
| [Run evidence](modules/run-evidence/README.md) | Independent historical LOG checks |

`ci.yml` selects the exact reference revision. Each fixture root receives a candidate snapshot with reference-owned modules, workflows and site files, preserving consumer configuration. The source checkout is used for assembly and independent reference checks only, not standalone Job execution. See [Minimal Test Plan](../fixtures/minimal/test/TEST_PLAN.md).

The separate multi-root test still exercises the aggregate consumer configuration. All normal acceptance stages share one runner. Independent Scenario CI and LOG remain separate.
