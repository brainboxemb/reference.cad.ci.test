# Test Plan — hosted consumer cancellation

References: test issue #35; reference issue #38 and development plan item 3.

## Inputs

Use the controlled standalone library EXP checkout and the read-only workflow previously verified by test issue #33. Use the same exact reference/runtime and verification pins. Do not modify the ordinary MAIN acceptance or consumer workflow template. Preserve EXP history.

## Procedure and expected results

1. Confirm the last passing EXP checkout and exact Git tree; record source and workflow identities.
2. Append one real unittest case that prints an entry marker and sleeps for 90 s, below the existing check watchdog. Push only the changed test file to EXP.
3. Observe the actual GitHub runner enter the consumer execution step. Push a fast-forward restoration of the original test bytes. The workflow's existing concurrency group must cancel the older running attempt.
4. Require the previous run's actual conclusion to be cancelled, and its log to show entry into the delayed test before cancellation. It must not reach successful completed-result verification or independent acceptance. Inspect any retained partial evidence; do not infer filesystem or process-tree cleanup from missing artifacts.
5. The replacement run must pass actual consumer execution and independent fixture verification on the exact restored source tree. No cancelled result may be mistaken for acceptance of the replacement revision.

## Limits

This tests actual GitHub supersession of a controlled EXP run, not arbitrary PR cancellation, full process-tree termination, completed-attempt LOG delivery or production workflow activation. Keep cancellation separate from ordinary test-failure evidence.
