# Local test infrastructure

This directory contains the test runner and shared verification code. The [Test Plan](../docs/dhf/verification/acceptance.md) defines which tests are run and why.

| Module | Responsibility |
| --- | --- |
| [CI](modules/ci/README.md) | Select and install the reference, run the tests and retain their results |
| [Run evidence](modules/run-evidence/README.md) | Verify LOG using the current Scenario results |

The fixture's root contains the installed reference. Its sibling test directory defines the Scenario inputs and expected results. The local runner does not define consumer behavior.
