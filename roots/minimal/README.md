# Minimal project

No CAD runtime or compiler. Explicit Job tasks use the reference's existing Python test runner. Scenario YAML describes requested tasks and independent expected outcomes. Normal host checks exclude this job-only root. The manual Scenario CI workflow creates a Job, schedules tasks through a GitHub matrix, retains the actual plan and per-task results, and verifies them separately without converting a genuine task failure into success. Cancellation uses a bounded wait task and the GitHub cancel action. No publication rights.
