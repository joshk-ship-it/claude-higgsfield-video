"""Stage 02: Claude turns each scene into a generation prompt.

A-roll -> HeyGen presenter direction. B-roll -> cinematic Higgsfield prompt + the character sheet.

Reads:  01_script/storyboard.json, templates/scene_prompt.md, templates/character_sheet.md, templates/brand_style.md
Writes: 02_scene_prompts/prompts.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (PROMPTS_DIR, StageError, claude_json, fill, load_storyboard,  # noqa: E402
                    read_template, run_stage, write_json)

SCHEMA = {
    "type": "object",
    "properties": {
        "prompts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "type": {"type": "string", "enum": ["aroll", "broll"]},
                    "prompt": {"type": "string"},
                },
                "required": ["id", "type", "prompt"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["prompts"],
    "additionalProperties": False,
}


def character_line(sheet):
    """The character sheet's bold fields as one line, appended to every B-roll prompt."""
    fields = [line.strip().replace("**", "") for line in sheet.splitlines() if line.strip().startswith("**")]
    return "Recurring character, keep identical: " + " ".join(fields)


def main():
    storyboard = load_storyboard()
    sheet = read_template("character_sheet.md")
    prompt = fill(
        read_template("scene_prompt.md"),
        storyboard=json.dumps(storyboard["scenes"], indent=2, ensure_ascii=False),
        character_sheet=sheet,
        brand_style=read_template("brand_style.md"),
    )
    by_id = {p["id"]: p for p in claude_json(prompt, SCHEMA)["prompts"]}

    character = character_line(sheet)
    out = []
    for scene in storyboard["scenes"]:
        p = by_id.get(scene["id"])
        if not p:
            raise StageError(f"Claude returned no prompt for scene {scene['id']}. Re-run this stage.")
        text = p["prompt"].strip()
        if scene["type"] == "broll":
            text = f"{text}\n\n{character}"
        out.append({"id": scene["id"], "type": scene["type"], "narration": scene["narration"], "prompt": text})

    write_json(PROMPTS_DIR / "prompts.json", out)
    n_b = sum(p["type"] == "broll" for p in out)
    print(f"Wrote prompts.json: {len(out) - n_b} A-roll directions, {n_b} B-roll prompts.")


if __name__ == "__main__":
    run_stage("02_scene_prompts", main)
