# Local CI acceptance module

`src/` owns the local runner and reference selection/installation. `tests/` contains independent CI and snapshot checks. `data/` contains explicit selections for the existing policy and multi-root tests. The standalone fixture installs the selected snapshot in its consumer root. See the [Test Plan](../../../fixtures/minimal/test/TEST_PLAN.md).
