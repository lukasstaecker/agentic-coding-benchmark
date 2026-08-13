# Agentic Coding Benchmark

A hackathon-ready harness for comparing Codex configurations on software quality, wall time, token usage, and estimated API-equivalent cost.

The first benchmark asks each configuration to build a polished Streamlit application that turns CAD drawings from images or PDFs into a best-effort 3D model.

## Configurations

| Variant | Added capability |
| --- | --- |
| `vanilla` | Common task prompt only; skills and multi-agent disabled |
| `skills` | Common task prompt plus the explicit `$cad-app-builder` repository skill |
| `subagents` | Common task prompt plus three read-only specialist advisers |

Every run uses the same starter snapshot, model, reasoning effort, timeout, sandbox, and evaluator. The variants differ only in their agent configuration.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
ruff check .
python -m benchmark.cli validate-config benchmark.yaml
python -m benchmark.cli prepare --variant vanilla
streamlit run dashboard/app.py
```

Run an official variant only after the task and evaluator are frozen:

```bash
python -m benchmark.cli run --variant vanilla
python -m benchmark.cli run-all
python -m benchmark.cli summarize
```

`run` invokes the locally installed `codex` executable. Raw run data stays in the ignored `runs/` directory. Only sanitized summaries and screenshots belong in `results/`.

## Team handoff

See [docs/ENGINEER_HANDOFF.md](docs/ENGINEER_HANDOFF.md) for branch ownership and acceptance commands, and [docs/HACKATHON_RUNBOOK.md](docs/HACKATHON_RUNBOOK.md) for the three-hour schedule and demo flow.

## Data and claims

Synthetic fixtures provide known geometry for quantitative checks. The IKEA KALLAX document is linked for the audience-facing demonstration and is never redistributed here. “General CAD” means transparent, best-effort reconstruction; it is not a manufacturing-grade accuracy claim.

## License

MIT. External inputs remain governed by their own licenses.
