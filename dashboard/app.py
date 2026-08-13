from __future__ import annotations

import json
from pathlib import Path

import plotly.express as px
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]


def load_records() -> list[dict]:
    paths = list((ROOT / "results").glob("*.json"))
    paths += list((ROOT / "runs").glob("*/record.json"))
    records = []
    for path in paths:
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return records


st.set_page_config(page_title="Agent Setup ROI", page_icon="⚖️", layout="wide")
st.title("Agent Setup ROI")
st.caption("Same model · same task · different ways of organizing Codex")

records = load_records()
if not records:
    st.info("No run records found yet. Sample results appear after the bootstrap fixture is generated.")
    st.stop()

reveal = st.toggle("Reveal configurations", value=False)
rows = []
for index, record in enumerate(records):
    evaluation = record.get("evaluation", {})
    quality = record.get(
        "total_quality",
        evaluation.get("automated_score", 0) + evaluation.get("human_score", 0),
    )
    rows.append(
        {
            "App": record.get("anonymous_label") or chr(65 + index),
            "Configuration": record.get("variant", "unknown") if reveal else "Hidden",
            "Quality": quality,
            "Cost (USD)": record.get("estimated_usd", 0),
            "Duration (min)": round(record.get("duration_seconds", 0) / 60, 1),
            "Input tokens": record.get("usage", {}).get("input_tokens", 0),
            "Output tokens": record.get("usage", {}).get("output_tokens", 0),
            "Subagents": record.get("subagent_count", 0),
        }
    )

fig = px.scatter(
    rows,
    x="Cost (USD)",
    y="Quality",
    color="Configuration",
    text="App",
    size="Duration (min)",
    hover_data=["Input tokens", "Output tokens", "Subagents"],
    title="Quality versus estimated API-equivalent cost",
)
fig.update_traces(textposition="top center")
fig.update_layout(height=520)
st.plotly_chart(fig, use_container_width=True)
st.dataframe(rows, use_container_width=True, hide_index=True)

selected = st.selectbox("Inspect a run", options=range(len(records)), format_func=lambda i: rows[i]["App"])
record = records[selected]
left, right = st.columns(2)
with left:
    st.subheader("Score breakdown")
    categories = record.get("evaluation", {}).get("categories", {})
    if categories:
        st.bar_chart(categories)
    else:
        st.caption("No evaluator categories recorded yet.")
with right:
    st.subheader("Run facts")
    st.json(
        {
            "status": record.get("exit_status"),
            "model": record.get("model"),
            "reasoning": record.get("reasoning_effort"),
            "commands": record.get("command_count", 0),
            "file changes": record.get("file_change_count", 0),
            "subagents": record.get("subagent_count", 0),
            "warnings": record.get("warnings", []),
        }
    )

st.warning("One run per setup is illustrative, not statistically significant.")
