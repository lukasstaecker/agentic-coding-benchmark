---
name: streamlit-product
description: Design polished Streamlit workflows for CAD drawing-to-3D applications. Use when implementing upload and page selection, reconstruction controls, progress and failure states, interactive Plotly model inspection, confidence communication, or export interactions.
---

# Design the Streamlit product

Build an interface that makes the drawing-to-model workflow understandable without prior knowledge of the benchmark.

## Shape the workflow

1. Present the purpose, supported inputs, and best-effort limitation immediately.
2. Lead the user through upload, document preview or page selection, reconstruction mode, generation, inspection, and export.
3. Keep primary controls visible after success or failure so the user can retry or switch to local mode.
4. Separate expensive work from rendering and store only safe, necessary state.
5. Launch the app headlessly before declaring the interface complete.

## Presentation rules

- Make upload, mode selection, and generation discoverable within seconds.
- Design intentional empty, loading, success, partial-success, and failure states.
- Show assumptions, extracted dimensions, confidence, and warnings beside the model.
- Render Plotly geometry with equal aspect ratios, useful camera defaults, readable lighting, and restrained colors.
- Provide clearly named downloads for the mesh and scene metadata only when valid artifacts exist.
- Preserve a useful local workflow when API assistance is unavailable.
- Keep geometry operations outside the Streamlit entrypoint so UI reruns remain predictable and testable.

Consume the geometry skill's validated scene rather than reimplementing reconstruction in the UI.
