from pathlib import Path

from benchmark.config import build_run_spec, load_config


def test_repository_config_is_valid() -> None:
    config = load_config(Path("benchmark.yaml"))
    assert set(config["variants"]) == {"vanilla", "skills", "subagents"}


def test_build_vanilla_spec() -> None:
    spec = build_run_spec(Path("benchmark.yaml"), "vanilla")
    assert spec.model == "gpt-5.6-terra"
    assert not spec.skills
    assert not spec.multi_agent
