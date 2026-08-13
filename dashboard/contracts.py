from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

LANES = {"main", "geometry", "ux", "qa"}
JUDGE_FIELDS = {
    "visual_polish": 15,
    "workflow_clarity": 10,
    "reconstruction_plausibility": 10,
    "honest_limitations": 5,
}


@dataclass(frozen=True)
class TimelineEvent:
    sequence: int
    lane: str
    kind: str
    label: str
    status: str = "completed"

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TimelineEvent:
        event = cls(
            sequence=int(value["sequence"]),
            lane=str(value["lane"]),
            kind=str(value["kind"]),
            label=str(value["label"]),
            status=str(value.get("status", "completed")),
        )
        if event.lane not in LANES:
            raise ValueError(f"Unknown timeline lane: {event.lane}")
        return event


@dataclass(frozen=True)
class TimelineRecord:
    run_id: str
    events: tuple[TimelineEvent, ...]
    schema_version: int = 1

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TimelineRecord:
        if int(value.get("schema_version", 0)) != 1:
            raise ValueError("Unsupported timeline schema")
        events = tuple(TimelineEvent.from_dict(item) for item in value.get("events", []))
        sequences = [event.sequence for event in events]
        if sequences != sorted(sequences) or len(sequences) != len(set(sequences)):
            raise ValueError("Timeline sequences must be unique and ordered")
        return cls(run_id=str(value["run_id"]), events=events)


@dataclass(frozen=True)
class JudgeScore:
    run_id: str
    anonymous_label: str
    visual_polish: float
    workflow_clarity: float
    reconstruction_plausibility: float
    honest_limitations: float
    total: float
    rationale: tuple[str, ...] = field(default_factory=tuple)
    evidence_gaps: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> JudgeScore:
        scores = {name: float(value[name]) for name in JUDGE_FIELDS}
        for name, maximum in JUDGE_FIELDS.items():
            if not 0 <= scores[name] <= maximum:
                raise ValueError(f"{name} must be between 0 and {maximum}")
        computed = sum(scores.values())
        supplied = float(value.get("total", computed))
        if abs(computed - supplied) > 0.01:
            raise ValueError("Judge total does not match category scores")
        return cls(
            run_id=str(value["run_id"]),
            anonymous_label=str(value["anonymous_label"]),
            total=computed,
            rationale=tuple(str(item) for item in value.get("rationale", [])),
            evidence_gaps=tuple(str(item) for item in value.get("evidence_gaps", [])),
            **scores,
        )


@dataclass(frozen=True)
class JudgeRecord:
    rubric_version: str
    prompt_version: str
    model: str
    reasoning_effort: str
    attempt_count: int
    usage: dict[str, int]
    estimated_usd: float
    scores: tuple[JudgeScore, ...]
    generated_at: str = ""
    response_id: str = ""
    schema_version: int = 1

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> JudgeRecord:
        if int(value.get("schema_version", 0)) != 1:
            raise ValueError("Unsupported judge schema")
        scores = tuple(JudgeScore.from_dict(item) for item in value.get("scores", []))
        run_ids = [score.run_id for score in scores]
        if len(run_ids) != len(set(run_ids)):
            raise ValueError("Judge scores contain duplicate run IDs")
        return cls(
            rubric_version=str(value["rubric_version"]),
            prompt_version=str(value["prompt_version"]),
            model=str(value["model"]),
            reasoning_effort=str(value["reasoning_effort"]),
            attempt_count=int(value["attempt_count"]),
            usage={str(key): int(item) for key, item in value.get("usage", {}).items()},
            estimated_usd=float(value.get("estimated_usd", 0)),
            scores=scores,
            generated_at=str(value.get("generated_at", "")),
            response_id=str(value.get("response_id", "")),
        )

    def score_by_run_id(self) -> dict[str, JudgeScore]:
        return {score.run_id: score for score in self.scores}
