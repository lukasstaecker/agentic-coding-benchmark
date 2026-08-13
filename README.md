# Agentic Coding Benchmark

A hackathon-ready harness for comparing Codex configurations on software quality, wall time, token usage, and estimated API-equivalent cost.

The first benchmark asks each configuration to build a polished Streamlit application that turns CAD drawings from images or PDFs into a best-effort 3D model.

## Configurations

| Variant | Added capability |
| --- | --- |
| `vanilla` | Common task prompt only; skills and multi-agent disabled |
| `skills` | Common task prompt plus three explicit geometry, product, and QA/security skills |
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

Before official runs exist, the dashboard loads three prominently labeled fictional records. Validate the blind judge evidence without making an API request:

```bash
python -m dashboard.judge \
  --manifest dashboard/sample_data/judge-manifest.json \
  --dry-run
```

A live judge run requires `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_API_KEY`. The endpoint may be an Azure OpenAI resource endpoint or a Microsoft Foundry project endpoint; the judge appends `/openai/v1/responses`. The run writes a separate sanitized sidecar, and its cost is reported as experiment overhead rather than build cost.

Run an official variant only after the task and evaluator are frozen:

```bash
python -m benchmark.cli run --variant vanilla
python -m benchmark.cli run-all
python -m benchmark.cli summarize
```

To run with a different Codex model, add model-specific rates to the optional
`pricing.models` mapping in `benchmark.yaml`, then override the configured default:

```yaml
pricing:
  per_million_tokens:  # Rates for the default `model`.
    input: 2.50
    cached_input: 0.25
    cache_write_input: 3.125
    output: 15.00
  models:
    another-model:
      per_million_tokens:
        input: 0.00
        cached_input: 0.00
        cache_write_input: 0.00
        output: 0.00
```

```bash
python -m benchmark.cli run --variant vanilla --model another-model
python -m benchmark.cli run-all --model another-model
python -m benchmark.cli summarize --model another-model
```

Use the actual rates for the selected model. The CLI rejects alternate models
without a pricing entry so estimated costs cannot silently use the wrong rates.
Alternate-model runs are stored below `runs/models/` so the default dashboard
cannot silently combine records from different models; use `summarize --model`
to inspect them.

`run` invokes the locally installed `codex` executable. Raw run data stays in the ignored `runs/` directory. Only sanitized summaries and screenshots belong in `results/`.

## Team handoff

See [docs/ENGINEER_HANDOFF.md](docs/ENGINEER_HANDOFF.md) for branch ownership, [docs/HACKATHON_RUNBOOK.md](docs/HACKATHON_RUNBOOK.md) for the three-hour schedule, and [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the six-minute presentation.

## Data and claims

Synthetic fixtures provide known geometry for quantitative checks. The IKEA KALLAX document is linked for the audience-facing demonstration and is never redistributed here. “General CAD” means transparent, best-effort reconstruction; it is not a manufacturing-grade accuracy claim.

## License

MIT. External inputs remain governed by their own licenses.
