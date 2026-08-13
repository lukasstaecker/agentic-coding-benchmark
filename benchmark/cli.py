from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from urllib.parse import quote

from .config import build_run_spec, load_config, load_pricing
from .models import RunSpec
from .runner import run_spec
from .workspace import prepare_workspace

DEFAULT_CONFIG = Path("benchmark.yaml")


def _isolate_alternate_model(spec: RunSpec, configured_model: str) -> RunSpec:
    """Keep alternate-model records out of the default dashboard input."""
    if spec.model == configured_model:
        return spec
    model_directory = f"model-{quote(spec.model, safe='')}"
    return replace(spec, results_dir=spec.results_dir / "models" / model_directory)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Benchmark Codex configurations")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate-config")
    validate.add_argument("path", nargs="?", type=Path)

    prepare = commands.add_parser("prepare")
    prepare.add_argument("--variant", required=True)
    prepare.add_argument("--destination", type=Path)
    prepare.add_argument("--force", action="store_true")

    run = commands.add_parser("run")
    run.add_argument("--variant", required=True)
    run.add_argument("--model")

    run_all = commands.add_parser("run-all")
    run_all.add_argument("--model")
    summarize = commands.add_parser("summarize")
    summarize.add_argument("--model")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    config_path = (
        (args.path or args.config) if args.command == "validate-config" else args.config
    )

    if args.command == "validate-config":
        config = load_config(config_path)
        print(f"Valid: {config['task_id']} ({len(config['variants'])} variants)")
        return 0

    config = load_config(config_path)
    if args.command == "prepare":
        spec = build_run_spec(config_path, args.variant)
        destination = args.destination or Path("workspaces") / args.variant
        print(prepare_workspace(spec, destination, force=args.force))
        return 0
    if args.command == "run":
        spec = build_run_spec(config_path, args.variant, model=args.model)
        spec = _isolate_alternate_model(spec, config["model"])
        record = run_spec(spec, load_pricing(config_path, model=spec.model))
        print(json.dumps(record.to_dict(), indent=2))
        return 0 if record.exit_status == "completed" else 1
    if args.command == "run-all":
        exit_code = 0
        for variant in config["variants"]:
            spec = build_run_spec(config_path, variant, model=args.model)
            spec = _isolate_alternate_model(spec, config["model"])
            record = run_spec(spec, load_pricing(config_path, model=spec.model))
            print(json.dumps(record.to_dict()))
            exit_code = max(exit_code, 0 if record.exit_status == "completed" else 1)
        return exit_code
    if args.command == "summarize":
        records = []
        invalid_records = 0
        selected_model = args.model or config["model"]
        results_dir = config_path.parent.resolve() / config["results_dir"]
        paths = set(results_dir.glob("*/record.json"))
        paths.update(results_dir.glob("models/*/*/record.json"))
        for path in sorted(paths):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as error:
                print(f"Warning: skipping {path}: {error}", file=sys.stderr)
                invalid_records += 1
                continue
            if not isinstance(record, dict):
                print(
                    f"Warning: skipping {path}: expected a JSON object",
                    file=sys.stderr,
                )
                invalid_records += 1
                continue
            if record.get("model") != selected_model:
                continue
            records.append(record)
        print(json.dumps(records, indent=2))
        return 1 if invalid_records else 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
