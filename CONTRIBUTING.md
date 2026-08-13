# Contributing

## Branch ownership

- `codex/harness`: `benchmark/`, root `benchmark.yaml`, and harness tests.
- `codex/task-eval`: `tasks/cad_3d/` and CAD evaluator tests.
- `codex/variants-demo`: `variants/`, `dashboard/`, and demo documentation.

Do not edit another workstream's owned files without coordinating first. Engineer 1 owns shared run schemas.

## Workflow

```bash
git fetch origin
git rebase origin/main
git push -u origin HEAD
gh pr create --fill
```

- Open small pull requests early.
- Never commit directly to `main` during the hackathon.
- Never commit secrets, raw uploads, raw Codex rollouts, personal paths, or unsanitized logs.
- Freeze the task and evaluator before official runs; failures caused by generated applications remain results.
- Retry only infrastructure failures that happen before useful model work starts.

## Checks

```bash
python -m pytest
ruff check .
python -m benchmark.cli validate-config benchmark.yaml
```
