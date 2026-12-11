# Library fixture acceptance

The product's normal unit tests remain in the sibling root. The independent repository CI checks project identity, selection, exact source revision and isolated host-test evidence using the shared [multi-root checks](../../../_local_root/modules/ci/tests/test_multi_root.py) and [project evidence checks](../../../_local_root/modules/ci/tests/test_project_evidence.py). The standalone test also runs the installed CI entrypoint from this fixture's root and verifies its local plan and host-test result. See the [Test Plan](../../../docs/dhf/verification/acceptance.md).

- [Hosted consumer Test Plan](TEST_PLAN.md)
