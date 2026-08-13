---
name: cad-geometry
description: Reconstruct best-effort 3D geometry from CAD drawing images and PDFs. Use when implementing document-to-scene extraction, dimension handling, contour and hole detection, primitive validation, mesh construction, or STL export for the CAD benchmark.
---

# Reconstruct CAD geometry

Follow the repository task prompt and public contracts. Keep geometry and document logic testable without Streamlit.

## Build the geometry pipeline

1. Inspect the starter contracts, fixtures, units, and dependency constraints.
2. Load the selected image or rendered PDF page while preserving its aspect ratio and source metadata.
3. Implement a deterministic local path before adding vision-assisted extraction.
4. Recover explicit dimensions, exterior contours, interior holes, and extrusion depth when the drawing supports them.
5. Represent results as a validated primitive scene with bounded numeric fields. Never execute model-generated code.
6. Convert the scene into non-empty mesh geometry and export it with scene metadata.

## Reconstruction rules

- Keep source coordinates, model coordinates, units, and scale conversions explicit.
- Prefer simple, defensible primitives and extrusions over unsupported geometric detail.
- Preserve holes and disconnected components when the drawing makes them observable.
- Use dimensions only when supplied or extracted; label all other geometry as best-effort.
- Return confidence, assumptions, and warnings alongside the scene.
- Validate finite dimensions, positive extents, primitive counts, mesh bounds, and export round-trips.

Hand the validated scene and reconstruction metadata to the product layer. Leave interaction design and security acceptance checks to their dedicated skills.
