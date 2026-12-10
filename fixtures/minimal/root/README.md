# Minimal product root

A minimal Python product fixture without CAD runtime or compiler dependencies. Its tests directory contains two normal unittest files. The reference selects them directly by test name; no additional task registry exists. The same operation can succeed, fail or delay based on the external Scenario input supplied as MINIMAL_ROOT_BEHAVIOUR. Only this fixture's mock interprets the input. The reference runner observes real subprocess exit codes. The explicit Job task is enabled; routine host-test discovery is disabled. The root owns the executable test tasks, not the external scenario selection or expected workflow outcomes.

At acceptance setup, the selected reference's modules, workflow files and website source are installed here from the candidate snapshot, without replacing the consumer configuration. Installed copies are generated on the runner. The external test does not belong to this root; see [Test Plan](../test/TEST_PLAN.md).
