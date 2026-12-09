"""Stage 01: Claude writes the voiceover script and storyboard from the brief.

Reads:  the brief (path given on the command line), templates/script_prompt.md, templates/brand_style.md
Writes: 01_script/script.md, 01_script/storyboard.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import SCRIPT_DIR, StageError, claude_json, fill, read_template, run_stage, write_json  # noqa: E402

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "caption": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "duration": {"type": "number"},
                    "narration": {"type": "string"},
                    "type": {"type": "string", "enum": ["aroll", "broll"]},
                    "visual": {"type": "string"},
                },
                "required": ["id", "duration", "narration", "type", "visual"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "caption", "scenes"],
    "additionalProperties": False,
}


def main():
    if len(sys.argv) < 2:
        raise StageError("Give the brief path, e.g. py run.py briefs/example.md")
    brief_path = Path(sys.argv[1])
    if not brief_path.exists():
        raise StageError(f"Brief not found: {brief_path}")

    prompt = fill(
        read_template("script_prompt.md"),
        brief=brief_path.read_text(encoding="utf-8"),
        brand_style=read_template("brand_style.md"),
    )
    data = claude_json(prompt, SCHEMA)
    if not data["scenes"]:
        raise StageError("Claude returned no scenes.")

    # File-safe, ordered ids regardless of what the model wrote.
    for i, scene in enumerate(data["scenes"], 1):
        scene["id"] = f"s{i:02d}"
    data["brief"] = str(brief_path)

    lines = [f"# {data['title']}", "", f"Brief: `{brief_path}`", "", "## Voiceover", ""]
    lines.append(" ".join(s["narration"].strip() for s in data["scenes"]))
    lines += ["", "## Scenes", ""]
    for s in data["scenes"]:
        lines.append(f"**{s['id']}** ({s['type']}, ~{s['duration']:.0f}s): {s['narration'].strip()}")
        lines.append(f"_Visual: {s['visual'].strip()}_")
        lines.append("")
    lines += ["## Post caption", "", data["caption"], ""]

    write_json(SCRIPT_DIR / "storyboard.json", data)
    (SCRIPT_DIR / "script.md").write_text("\n".join(lines), encoding="utf-8")
    total = sum(s["duration"] for s in data["scenes"])
    print(f"Wrote script.md and storyboard.json: {len(data['scenes'])} scenes, ~{total:.0f}s.")


if __name__ == "__main__":
    run_stage("01_script", main)
