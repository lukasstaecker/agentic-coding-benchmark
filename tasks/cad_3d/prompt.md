# Build a CAD drawing-to-3D Streamlit app

Build a visually polished Python 3.10 Streamlit application in this repository. The app must accept a CAD drawing as PNG, JPEG, or PDF and generate a transparent, best-effort 3D model.

## Required user experience

- Use `app.py` as the entry point.
- Accept PNG, JPEG, and PDF uploads up to 20 MB.
- Render PDF thumbnails and let the user select up to three pages.
- Display the source drawing beside an interactive Plotly 3D viewport.
- Show dimensions, units, confidence, assumptions, and warnings.
- Let users adjust scale or reference width and extrusion depth, then regenerate.
- Export both STL and the normalized scene JSON.
- Make the interface feel designed: clear hierarchy, useful empty/loading/error states, and responsive layout.

## Two reconstruction paths

1. **Local mode** must work without credentials. Implement grayscale/threshold/contour processing for one dominant closed 2D profile, including interior holes when practical, and extrude it using user-provided scale and depth.
2. **AI-assisted mode** may use an OpenAI API key supplied through `OPENAI_API_KEY` or a password input. Send only the selected rendered pages and the user's hint. Request a structured primitive scene, validate it, and convert it to geometry.

AI-assisted mode must fail safely back to the local workflow. Never execute model-generated Python, OpenSCAD, shell commands, or other code. Do not store, display, or log API keys.

## Public contracts

Preserve and implement the interfaces described in `contracts.py`:

- `load_document(data, mime_type, page_indices) -> list[Image]`
- `reconstruct_local(image, settings) -> ReconstructionResult`
- `build_mesh(scene: SceneSpec) -> mesh`
- `export_stl(result: ReconstructionResult) -> bytes`

The normalized scene supports additive boxes, cylinders, and extruded polygons. Reliable boolean cuts are welcome but not required. Add tests covering valid images, multipage PDFs, local reconstruction, valid and malformed AI responses, missing credentials, and STL export.

## Definition of done

- `streamlit run app.py --server.headless true` starts successfully.
- `python -m pytest` passes.
- The app remains usable without an API key.
- README setup instructions are complete and truthful.
- No secrets or downloaded proprietary documents are committed.

This is a hackathon prototype. Describe reconstruction as best-effort and avoid manufacturing-grade accuracy claims.
