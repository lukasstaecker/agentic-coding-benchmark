# Engineer handoff

Start by cloning the shared repository and creating your assigned branch. Open a small PR early so interfaces can be reviewed before integration.

## Engineer 1 — Harness and telemetry

```bash
git clone https://github.com/lukasstaecker/agentic-coding-benchmark.git
cd agentic-coding-benchmark
git switch -c codex/harness
```

Own `benchmark/`, `benchmark.yaml`, root harness tests, and shared Python tooling. Stabilize `RunSpec`, `TokenUsage`, `RunRecord`, and evaluator result shapes first. Complete isolated execution, JSONL capture, child-thread usage reconciliation, timeout handling, cost calculation, and CLI commands.

Acceptance:

```bash
python -m pytest tests
python -m benchmark.cli --help
python -m benchmark.cli prepare --variant vanilla
```

## Engineer 2 — CAD task and evaluator

```bash
git clone https://github.com/lukasstaecker/agentic-coding-benchmark.git
cd agentic-coding-benchmark
git switch -c codex/task-eval
```

Own `tasks/cad_3d/`. Freeze the prompt and contracts, strengthen the original fixtures, and implement the 60-point evaluator for startup/upload, local geometry, document handling, AI fallback, export, safety, and tests. Keep IKEA inputs as external links.

Acceptance:

```bash
python -m pytest tasks/cad_3d/tests
python -m tasks.cad_3d.evaluate --workspace tasks/cad_3d/starter
```

## Engineer 3 — Variants, dashboard, and demo

```bash
git clone https://github.com/lukasstaecker/agentic-coding-benchmark.git
cd agentic-coding-benchmark
git switch -c codex/variants-demo
```

Own `variants/`, `dashboard/`, and demo assets. Keep all three skills instruction-only. Preserve exactly three read-only advisers for the subagent variant. The dashboard joins immutable run records with sanitized timeline and blind LLM-judge sidecars. Prepare offline screenshots and the six-minute presentation.

Acceptance:

```bash
python -m pytest dashboard/tests
python -m dashboard.judge --manifest dashboard/sample_data/judge-manifest.json --dry-run
streamlit run dashboard/app.py
```

## Shared workflow

```bash
git fetch origin
git rebase origin/main
git push -u origin HEAD
gh pr create --fill
```

Merge order: harness schemas, CAD task/evaluator, variants/dashboard, integration fixes. Tag the frozen baseline `benchmark-v0` before official runs.
