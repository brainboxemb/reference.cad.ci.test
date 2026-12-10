# Library fixture acceptance

The product's normal unit tests remain in the sibling root. The independent repository CI checks project identity, selection, exact source revision and isolated host-test evidence using the shared [multi-root checks](../../../_local_root/modules/ci/tests/test_multi_root.py) and [project evidence checks](../../../_local_root/modules/ci/tests/test_project_evidence.py). No duplicate fixture-specific runner or scenario is required for the current host-check scope.
