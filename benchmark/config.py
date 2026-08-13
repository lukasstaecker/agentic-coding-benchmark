from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .models import RunSpec
from .pricing import Pricing


REQUIRED_KEYS = {
    "task_id",
    "task_prompt",
    "starter_snapshot",
    "results_dir",
    "model",
    "reasoning_effort",
    "timeout_minutes",
    "pricing",
    "variants",
}


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    missing = REQUIRED_KEYS - set(config or {})
    if missing:
        raise ValueError(f"Missing configuration keys: {', '.join(sorted(missing))}")
    return config


def build_run_spec(config_path: Path, variant: str) -> RunSpec:
    config = load_config(config_path)
    variants = config["variants"]
    if variant not in variants:
        raise ValueError(f"Unknown variant: {variant}")
    variant_config = variants[variant]
    root = config_path.parent.resolve()
    return RunSpec(
        task_id=config["task_id"],
        variant=variant,
        model=config["model"],
        reasoning_effort=config["reasoning_effort"],
        timeout_minutes=int(config["timeout_minutes"]),
        task_prompt=root / config["task_prompt"],
        starter_snapshot=root / config["starter_snapshot"],
        overlay=root / variant_config["overlay"],
        results_dir=root / config["results_dir"],
        multi_agent=bool(variant_config.get("multi_agent", False)),
        skills=bool(variant_config.get("skills", False)),
        prompt_prefix=str(variant_config.get("prompt_prefix", "")),
    )


def load_pricing(config_path: Path) -> Pricing:
    rates = load_config(config_path)["pricing"]["per_million_tokens"]
    return Pricing(
        input_per_million=float(rates["input"]),
        cached_input_per_million=float(rates["cached_input"]),
        cache_write_input_per_million=float(rates["cache_write_input"]),
        output_per_million=float(rates["output"]),
    )
