---
name: cad-app-builder
description: Build and validate secure Streamlit applications that reconstruct best-effort 3D geometry from CAD drawing images or PDFs. Use for the CAD drawing-to-3D benchmark, especially document ingestion, local contour extrusion, structured vision extraction, interactive mesh display, export, and resilience testing.
---

# Build the CAD app

Follow the repository task prompt and public contracts exactly. Preserve freedom in module layout and visual direction.

## Work in this order

1. Inspect the starter contracts, fixtures, and dependency constraints.
2. Separate document loading, reconstruction, mesh construction, export, and Streamlit presentation so geometry logic is testable without the UI.
3. Make local mode functional before adding API-assisted behavior.
4. Represent AI output as a validated primitive scene. Never execute generated code.
5. Build the complete upload-to-export path before visual polish.
6. Run tests and launch the headless Streamlit server before declaring completion.

## Guardrails

- Treat PDFs and images as untrusted input; enforce type, size, and page limits.
- Keep the API key in memory only and avoid including it in cache keys, logs, exceptions, or exported JSON.
- Retain the upload and local controls after an AI failure.
- Explain confidence and assumptions beside the model.
- Use quantitative language only for dimensions explicitly supplied or extracted; call all other reconstruction best-effort.

## Quality checklist

- A first-time user can identify upload, mode, and generate actions within seconds.
- Empty, loading, success, and failure states are intentional.
- Plotly geometry uses equal aspect ratios, useful camera defaults, and readable lighting/colors.
- Exports contain non-empty geometry and scene metadata.
- Tests cover the pure geometry path, PDF selection, malformed structured output, missing credentials, and STL round-trip.
