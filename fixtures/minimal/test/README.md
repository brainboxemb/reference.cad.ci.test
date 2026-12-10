# Minimal consumer acceptance

Start with the [Test Plan](TEST_PLAN.md). It describes setup, exact scenario inputs, expected outcomes and the verification method.

No CAD runtime or compiler. The baseline suite runs all four finite scenarios on one machine with one environment setup. Job tasks reuse the existing Python test runner, including explicit local parallel execution. Scenario definitions own the Job request, mocked consumer behavior and independent expected results. Success and failure use the same test operation; neither the reference runner nor _local_root selects the mocked outcome. Deliberate failures remain actual task failures; the suite passes only when all expected outcomes match. An unselected task starts no subprocess. Cancellation uses a separate bounded lifecycle test. Keep planning, execution and verification in software; GitHub workflow YAML only orchestrates setup, the suite entrypoint and evidence retention.

The test action selects existing unittest files directly by name. No task registry is installed or read by the consumer.
