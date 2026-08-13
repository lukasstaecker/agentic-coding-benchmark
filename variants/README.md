# Frozen benchmark variants

Only the overlay changes between runs. The task, starter snapshot, model, reasoning effort, timeout, machine, sandbox, and evaluator stay fixed.

- `vanilla`: no instructions beyond the shared task prompt.
- `skills`: one instruction-only `$cad-app-builder` skill; it contains no production code or evaluator answers.
- `subagents`: exactly three parallel, read-only advisers. The main agent alone edits files and waits for all advisers.

Run `python -m pytest dashboard/tests/test_variants.py` to check the overlays for accidental answer leakage.
