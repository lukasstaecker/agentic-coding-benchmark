from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

# ``streamlit run dashboard/app.py`` places ``dashboard/`` on sys.path rather
# than the repository root, so the package import below otherwise fails.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.data import (
    cache_share,
    latest_judge_scores,
    load_dashboard_data,
    pareto_run_ids,
    quality_score,
)

st.set_page_config(page_title="Agent Setup ROI", page_icon="◈", layout="wide")
st.markdown(
    """
    <style>
    :root {color-scheme: light;}
    .stApp {background: #f6f4ef; color: #17212b;}
    [data-testid="stMainBlockContainer"] {padding-top: 2.25rem;}
    [data-testid="stMetric"] {background: white; border: 1px solid #d8d3c8; border-radius: 14px; padding: 14px;}
    [data-testid="stMetricLabel"] p {color: #43515d !important; opacity: 1;}
    [data-testid="stMetricValue"] p {color: #17212b !important; opacity: 1;}
    [data-testid="stMetricDelta"] p {color: #24613f !important; opacity: 1;}
    [data-testid="stWidgetLabel"] p {color: #17212b !important; opacity: 1;}
    [data-testid="stCaptionContainer"] p {color: #53616c !important; opacity: 1;}
    [data-testid="stBaseButton-secondary"] {
      background: #17324d; border-color: #17324d; color: white;
    }
    [data-testid="stBaseButton-secondary"] p {color: white !important;}
    [data-testid="stBaseButton-secondary"]:hover:not(:disabled) {
      background: #006d77; border-color: #006d77; color: white;
    }
    [data-testid="stBaseButton-secondary"]:disabled {
      background: #e3e0d8; border-color: #c8c3b9; color: #59636c; opacity: 1;
    }
    [data-testid="stBaseButton-secondary"]:disabled p {color: #59636c !important;}
    [data-testid="stCheckbox"] label > div:first-of-type {
      background: #c5cbc8; border: 1px solid #68747c;
    }
    [data-testid="stCheckbox"] label > span:has(input:checked) + div {
      background: #006d77; border-color: #006d77;
    }
    [data-testid="stAlert"] {color: #17212b;}
    [data-testid="stAlert"] * {color: #17212b !important;}
    .hero {padding: 1.4rem 1.6rem; border-radius: 20px; color: white;
      background: linear-gradient(115deg,#13293d,#006d77 72%,#ad5538); margin-bottom: 1rem;}
    .hero * {color: white !important;}
    .eyebrow {font-size:.75rem; letter-spacing:.14em; text-transform:uppercase; opacity:.88;}
    .hero h1 {font-size:2.4rem; margin:.25rem 0;}
    .hero p {max-width:760px; margin:0; opacity:.88;}
    </style>
    <div class="hero">
      <div class="eyebrow">Hackathon experiment · CAD drawing to 3D</div>
      <h1>How much agent setup is worth it?</h1>
      <p>Same task, GPT-5.6 Terra, medium reasoning, 45-minute limit, and evaluator. Only the way Codex is organized changes.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

data = load_dashboard_data()
if not data.records:
    st.error("No benchmark or sample records were found.")
    st.stop()
if data.using_samples:
    st.warning("Demo mode — these three records are fictional and exist only to exercise the dashboard before official runs.")
for warning in data.warnings:
    st.caption(warning)

reveal = st.toggle("Reveal Vanilla / Skill / Subagents", value=False)
judge_scores = {**latest_judge_scores(data.judges), **data.embedded_judges}
rows: list[dict[str, Any]] = []
for index, record in enumerate(data.records):
    run_id = str(record["run_id"])
    label = str(record.get("anonymous_label") or chr(65 + index)).replace("App ", "")
    judge = judge_scores.get(run_id)
    rows.append(
        {
            "run_id": run_id,
            "App": f"App {label}",
            "Configuration": str(record.get("variant", "unknown")) if reveal else "Hidden",
            "quality": quality_score(record, judge),
            "cost": float(record.get("estimated_usd", 0)),
            "duration": float(record.get("duration_seconds", 0)) / 60,
            "exit_status": str(record.get("exit_status", "unknown")),
            "record": record,
            "judge": judge,
        }
    )

efficient = pareto_run_ids(rows)
for row in rows:
    row["Frontier"] = "Pareto efficient" if row["run_id"] in efficient else "Dominated"

st.subheader("Quality versus build cost")
left, right = st.columns([3, 1])
with left:
    figure = px.scatter(
        rows,
        x="cost",
        y="quality",
        color="Frontier",
        text="App",
        size="duration",
        hover_data={"Configuration": True, "cost": ":.3f", "quality": ":.1f", "duration": ":.1f"},
        labels={"cost": "Estimated build cost (USD)", "quality": "Quality (0–100)", "duration": "Minutes"},
        color_discrete_map={"Pareto efficient": "#006d77", "Dominated": "#ad5538"},
    )
    frontier = sorted((row for row in rows if row["run_id"] in efficient), key=lambda item: item["cost"])
    if len(frontier) > 1:
        figure.add_trace(go.Scatter(x=[r["cost"] for r in frontier], y=[r["quality"] for r in frontier], mode="lines", line={"dash": "dot", "color": "#006d77"}, name="Frontier"))
    figure.update_traces(textposition="top center")
    figure.update_layout(
        template="plotly_white",
        height=480,
        plot_bgcolor="rgba(255,255,255,.72)",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#17212b"},
        legend={"bgcolor": "rgba(255,255,255,.8)"},
    )
    st.plotly_chart(figure, width="stretch")
with right:
    st.markdown("**How to read this**")
    st.write("Up and left is better. A point is dominated when another successful run is at least as good and no more expensive.")
    st.metric("Efficient configurations", len(efficient), f"of {len(rows)} runs")
    judge_cost = sum(record.estimated_usd for record in data.judges)
    if not judge_cost:
        embedded_calls = {
            str(judge["response_id"]): float(judge.get("estimated_usd", 0))
            for record in data.records
            if isinstance((judge := record.get("judge")), dict) and judge.get("response_id")
        }
        judge_cost = sum(embedded_calls.values())
    st.metric("Judge overhead", f"${judge_cost:.4f}", "excluded from build cost")

table_rows = [
    {
        "App": row["App"],
        "Configuration": row["Configuration"],
        "Quality": row["quality"],
        "Build cost": row["cost"],
        "Minutes": round(row["duration"], 1),
        "Frontier": row["Frontier"],
    }
    for row in rows
]
st.dataframe(table_rows, hide_index=True, width="stretch")

selected_label = st.selectbox("Inspect a run", [row["App"] for row in rows])
selected = next(row for row in rows if row["App"] == selected_label)
record = selected["record"]
judge = selected["judge"]
usage = record.get("usage") or {}
metrics = st.columns(6)
metrics[0].metric("Quality", f"{selected['quality']:.0f}/100")
metrics[1].metric("Build cost", f"${selected['cost']:.3f}")
metrics[2].metric("Duration", f"{selected['duration']:.1f} min")
metrics[3].metric("Tokens", f"{int(usage.get('input_tokens', 0)) + int(usage.get('output_tokens', 0)):,}")
metrics[4].metric("Cached share", f"{cache_share(record):.0%}")
metrics[5].metric("Subagents", int(record.get("subagent_count", 0)))

score_col, facts_col = st.columns(2)
with score_col:
    st.subheader("Score breakdown")
    evaluation = record.get("evaluation") or {}
    score_rows = [
        {"Category": name.replace("_", " ").title(), "Points": value, "Source": "Automated"}
        for name, value in (evaluation.get("categories") or {}).items()
    ]
    if judge:
        score_rows.extend(
            {"Category": name.replace("_", " ").title(), "Points": getattr(judge, name), "Source": "LLM judge"}
            for name in ("visual_polish", "workflow_clarity", "reconstruction_plausibility", "honest_limitations")
        )
    if score_rows:
        score_figure = px.bar(
            score_rows,
            x="Points",
            y="Category",
            color="Source",
            orientation="h",
            color_discrete_map={"Automated": "#006d77", "LLM judge": "#ad5538"},
        )
        score_figure.update_layout(
            template="plotly_white",
            height=380,
            plot_bgcolor="white",
            paper_bgcolor="rgba(0,0,0,0)",
            font={"color": "#17212b"},
            legend={"bgcolor": "rgba(255,255,255,.8)"},
        )
        st.plotly_chart(score_figure, width="stretch")
    else:
        st.caption("No category scores are available.")
with facts_col:
    st.subheader("Run facts")
    st.json(
        {
            "status": record.get("exit_status"),
            "configuration": record.get("variant") if reveal else "Hidden",
            "model": record.get("model"),
            "reasoning": record.get("reasoning_effort"),
            "commands": record.get("command_count", 0),
            "file_changes": record.get("file_change_count", 0),
            "warnings": record.get("warnings", []),
        }
    )

if judge:
    st.subheader("Blind LLM judge")
    rationale_col, gap_col = st.columns(2)
    with rationale_col:
        st.markdown("**Rationale**")
        for item in judge.rationale:
            st.write(f"• {item}")
    with gap_col:
        st.markdown("**Evidence gaps**")
        if judge.evidence_gaps:
            for item in judge.evidence_gaps:
                st.write(f"• {item}")
        else:
            st.write("No gaps recorded.")

st.subheader("Event sequence")
st.caption("Ordered actions, not elapsed wall-clock time. Published labels are sanitized and contain no prompts or command output.")
timeline = data.timelines.get(selected["run_id"])
if timeline and timeline.events:
    state_key = f"event_index_{selected['run_id']}"
    autoplay_key = f"autoplay_{selected['run_id']}"
    st.session_state.setdefault(state_key, 1)
    st.session_state.setdefault(autoplay_key, False)
    st.session_state[state_key] = min(st.session_state[state_key], len(timeline.events))
    controls = st.columns([1, 1, 1, 2])
    if controls[0].button("Previous", disabled=st.session_state[state_key] <= 1):
        st.session_state[state_key] -= 1
    if controls[1].button("Next", disabled=st.session_state[state_key] >= len(timeline.events)):
        st.session_state[state_key] += 1
    if controls[2].button("Reset"):
        st.session_state[state_key] = 1
        st.session_state[autoplay_key] = False
    speed = controls[3].slider("Autoplay speed (events/sec)", 1, 5, 2)
    visible = timeline.events[: st.session_state[state_key]]
    event_rows = [{"Sequence": event.sequence, "Lane": event.lane, "Event": event.label, "Kind": event.kind} for event in visible]
    lane_figure = px.scatter(event_rows, x="Sequence", y="Lane", color="Kind", hover_name="Event", symbol="Kind")
    lane_figure.update_traces(marker={"size": 14})
    lane_figure.update_layout(
        template="plotly_white",
        height=280,
        plot_bgcolor="white",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#17212b"},
        legend={"bgcolor": "rgba(255,255,255,.8)"},
    )
    st.plotly_chart(lane_figure, width="stretch")
    current = visible[-1]
    st.info(f"Step {current.sequence}/{len(timeline.events)} · {current.lane}: {current.label}")
    if st.button("Stop autoplay" if st.session_state[autoplay_key] else "Autoplay remaining events", disabled=st.session_state[state_key] >= len(timeline.events)):
        st.session_state[autoplay_key] = not st.session_state[autoplay_key]
    if st.session_state[autoplay_key] and st.session_state[state_key] < len(timeline.events):
        time.sleep(1 / speed)
        st.session_state[state_key] += 1
        if st.session_state[state_key] >= len(timeline.events):
            st.session_state[autoplay_key] = False
        st.rerun()
else:
    st.caption("No sanitized event sequence is available for this run.")

st.warning("One run per configuration is illustrative, not statistically significant. Judge cost is experiment overhead and is not included in build cost.")
