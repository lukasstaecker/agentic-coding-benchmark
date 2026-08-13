# Subagent workflow

For the benchmark task, delegate exactly three independent, read-only advisory tasks before implementation:

1. A geometry and document-processing adviser proposes the local contour/extrusion pipeline and safe structured scene representation.
2. A Streamlit UX adviser proposes the information architecture, visual hierarchy, interaction states, and 3D presentation.
3. A QA and security adviser identifies acceptance tests, failure modes, secret-handling risks, and validation checks.

Spawn all three advisers in parallel, ask them not to edit files, wait for all three, and summarize their recommendations. The main agent must perform every file edit, integrate the recommendations, run tests, and deliver the application. Do not create additional subagents.
