# Six-minute audience demo

## Before the room fills

- Run all official variants from the frozen `benchmark-v0` tag.
- Open each generated app and capture the same three states: landing/upload, synthetic result, and KALLAX result or honest failure.
- Build a blind evidence manifest, run the judge once, and copy only sanitized records, timelines, judgment, and screenshots to `results/`.
- Sanitize each raw event log with `python -m dashboard.timeline --source runs/<id>/events.jsonl --output results/timeline-<id>.json --run-id <id>`.
- Launch `streamlit run dashboard/app.py`; verify blind mode and keep the offline screenshots open as fallback.

## Script

| Time | Screen | Talk track |
| --- | --- | --- |
| 0:00–0:40 | Drawing and 3D target | “Can an agent turn this flat engineering document into a useful 3D model?” |
| 0:40–1:30 | Experiment header | The model, prompt, machine, time limit, and evaluator are fixed. Only agent organization changes. |
| 1:30–2:30 | Apps A/B/C | Show identical inputs and compare outputs without naming the configurations. |
| 2:30–3:30 | Cost/quality chart | Explain “up and left is better” and point out the Pareto frontier. |
| 3:30–4:20 | Event sequence | Contrast a direct run with three parallel read-only advisers. Say explicitly that this is ordered replay, not elapsed time. |
| 4:20–5:10 | Score breakdown | Automated tests provide 60 points; a blind multimodal judge provides 40. Judge overhead is separate. |
| 5:10–5:40 | Reveal toggle | Reveal Vanilla, Skill, and Subagents. Ask the audience whether their guess was right. |
| 5:40–6:00 | Final chart | State the best quality/cost trade-off and the limitation: one run per configuration is illustrative. |

## Offline fallback assets

Save sanitized PNGs in `results/screenshots/`: original drawing, each final app, blind chart, Pareto chart, event sequence, and revealed chart. Do not commit raw uploads, event logs, local paths, API responses, or an IKEA PDF.

KALLAX source URL: https://www.ikea.com/us/en/assembly_instructions/kallax-shelf-unit-white-stained-oak-effect__AA-1926802-5-2.pdf
