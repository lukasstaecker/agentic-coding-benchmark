---
name: cad-qa-security
description: Validate the safety, resilience, and correctness of CAD drawing-to-3D Streamlit applications. Use when handling untrusted images or PDFs, protecting API keys, validating structured model output, testing fallback behavior, or verifying mesh and STL exports.
---

# Validate CAD app quality and security

Treat document ingestion, model output, and exported geometry as explicit trust boundaries.

## Apply guardrails

- Enforce allowed file types, byte limits, PDF page limits, and bounded raster dimensions before expensive processing.
- Keep API keys in memory only. Exclude them from logs, exceptions, caches, session exports, and metadata.
- Validate model output against a constrained primitive schema with finite numeric bounds and collection limits.
- Never execute generated code or commands.
- Convert parsing and API failures into actionable UI messages while retaining local controls.
- Avoid exposing uploaded content, local filesystem paths, prompts, or credentials in artifacts.

## Test before completion

1. Exercise application startup and the complete upload-to-export path.
2. Test deterministic local reconstruction, including holes and non-empty mesh output.
3. Test PDF page selection and malformed or oversized inputs.
4. Mock valid, malformed, and refused model responses plus missing credentials and API failure.
5. Verify fallback mode remains usable after assisted reconstruction fails.
6. Round-trip the STL export and confirm finite, non-empty geometry.
7. Run the generated application's tests and a headless Streamlit smoke launch.

Report unresolved risks and unsupported cases explicitly; do not convert best-effort reconstruction into an accuracy claim.
