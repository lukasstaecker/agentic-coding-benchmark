from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RunSpec:
    task_id: str
    variant: str
    model: str
    reasoning_effort: str
    timeout_minutes: int
    task_prompt: Path
    starter_snapshot: Path
    overlay: Path
    results_dir: Path
    multi_agent: bool = False
    skills: bool = False
    prompt_prefix: str = ""


@dataclass
class TokenUsage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_output_tokens: int = 0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            cached_input_tokens=self.cached_input_tokens + other.cached_input_tokens,
            cache_write_input_tokens=(
                self.cache_write_input_tokens + other.cache_write_input_tokens
            ),
            output_tokens=self.output_tokens + other.output_tokens,
            reasoning_output_tokens=(
                self.reasoning_output_tokens + other.reasoning_output_tokens
            ),
        )

    @classmethod
    def from_mapping(cls, value: dict[str, Any] | None) -> "TokenUsage":
        value = value or {}
        return cls(
            input_tokens=int(value.get("input_tokens", 0)),
            cached_input_tokens=int(value.get("cached_input_tokens", 0)),
            cache_write_input_tokens=int(value.get("cache_write_input_tokens", 0)),
            output_tokens=int(value.get("output_tokens", 0)),
            reasoning_output_tokens=int(value.get("reasoning_output_tokens", 0)),
        )


@dataclass
class EvaluationResult:
    automated_score: float = 0.0
    automated_max: float = 60.0
    human_score: float = 0.0
    human_max: float = 40.0
    categories: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def total_quality(self) -> float:
        return self.automated_score + self.human_score


@dataclass
class RunRecord:
    run_id: str
    anonymous_label: str
    variant: str
    codex_version: str
    model: str
    reasoning_effort: str
    start_time: str
    duration_seconds: float
    exit_status: str
    root_thread_id: str | None = None
    child_thread_ids: list[str] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=TokenUsage)
    estimated_usd: float = 0.0
    command_count: int = 0
    file_change_count: int = 0
    subagent_count: int = 0
    evaluation: EvaluationResult = field(default_factory=EvaluationResult)
    artifact_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["total_quality"] = self.evaluation.total_quality
        return value
