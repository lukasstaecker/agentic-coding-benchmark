# Three-hour hackathon runbook

## Schedule

| Time | Engineer 1 | Engineer 2 | Engineer 3 |
| --- | --- | --- | --- |
| 0:00–0:20 | Freeze schemas and runner interface | Freeze prompt/contracts and fixtures | Freeze overlays and dashboard input |
| 0:20–0:45 | Complete telemetry runner | Complete evaluator | Complete dashboard shell |
| 0:45–1:35 | Run vanilla | Run skills | Run subagents |
| 1:35–2:05 | Parse cost/telemetry | Run automated scoring | Launch apps and capture blind judge evidence |
| 2:05–2:35 | Populate dashboard | Verify geometry/exports | Run blind LLM judge, KALLAX demo, and replay |
| 2:35–3:00 | Freeze, rehearse, retain offline fallbacks | Freeze and rehearse | Freeze and rehearse |

## Official-run rules

- Tag the common baseline before starting.
- Use one uninterrupted run per variant and no human follow-up.
- Keep model, reasoning, timeout, machine, sandbox, starter snapshot, and evaluator identical.
- Retry only failures before useful model work begins.
- Keep raw output in ignored `runs/`; publish sanitized summaries only.
- Score Apps A/B/C blind and reveal configurations afterward.

## Six-minute demo

1. Ask which setup builds the best software per euro.
2. Show drawing-to-3D on the known synthetic fixture.
3. Compare Apps A/B/C blind.
4. Run or replay KALLAX with supplied dimensions: 1470 × 390 × 1465 mm.
5. Replay the agent timelines and reveal configurations.
6. Show quality versus estimated cost and state the one-run limitation.

KALLAX assembly document:
https://www.ikea.com/us/en/assembly_instructions/kallax-shelf-unit-white-stained-oak-effect__AA-1926802-5-2.pdf
