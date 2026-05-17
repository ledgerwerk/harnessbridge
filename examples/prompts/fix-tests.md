---
description: Run tests and fix the first failure
harness: pi
model: openai/gpt-5.1
variant: high
---

Run the project test suite.
If tests fail, fix only the first failing behavior.
After editing, rerun the focused test and report the command.

Extra context:
$@
