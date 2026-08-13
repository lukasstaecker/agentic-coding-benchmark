from pathlib import Path

import pytest

from benchmark.config import build_run_spec, load_config, load_pricing


def test_repository_config_is_valid() -> None:
    config = load_config(Path("benchmark.yaml"))
    assert set(config["variants"]) == {"vanilla", "skills", "subagents"}


def test_build_vanilla_spec() -> None:
    spec = build_run_spec(Path("benchmark.yaml"), "vanilla")
    assert spec.model == "gpt-5.6-terra"
    assert not spec.skills
    assert not spec.multi_agent


def test_build_spec_accepts_model_override() -> None:
    spec = build_run_spec(Path("benchmark.yaml"), "vanilla", model="other-model")

    assert spec.model == "other-model"


def test_alternate_model_requires_pricing() -> None:
    with pytest.raises(ValueError, match="Missing pricing for model: other-model"):
        load_pricing(Path("benchmark.yaml"), model="other-model")
