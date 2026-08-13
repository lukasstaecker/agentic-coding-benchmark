from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_variant_overlays_are_instruction_only_and_do_not_leak_answers():
    files = [path for path in (ROOT / "variants").rglob("*") if path.is_file() and path.name != ".gitkeep"]
    text = "\n".join(path.read_text(encoding="utf-8", errors="ignore") for path in files).lower()
    forbidden = ["ground_truth.json", "tasks.cad_3d.evaluate", "1470 × 390 × 1465", "def build_mesh(", "def reconstruct_local("]
    assert not any(term in text for term in forbidden)
    assert not list((ROOT / "variants").rglob("*.py"))


def test_subagent_overlay_freezes_exactly_three_read_only_advisers():
    text = (ROOT / "variants/subagents/AGENTS.md").read_text(encoding="utf-8").lower()
    assert "exactly three" in text
    assert "read-only" in text
    assert "main agent must perform every file edit" in text


def test_skill_overlay_is_discoverable():
    skill = ROOT / "variants/skills/.agents/skills/cad-app-builder/SKILL.md"
    assert skill.exists()
    assert "name: cad-app-builder" in skill.read_text(encoding="utf-8")
