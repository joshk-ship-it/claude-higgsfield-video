"""Run the whole pipeline: py run.py briefs/example.md

Each stage reads the previous folder and writes its own. A stage whose output already
exists is skipped, so re-running picks up where it stopped. Delete a folder's output
files to redo that stage (and the ones after it).

py run.py --clean   removes every generated file (scripts, templates and .env are kept).
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def scene_ids(kind):
    path = ROOT / "01_script" / "storyboard.json"
    if not path.exists():
        return None
    return [s["id"] for s in json.loads(path.read_text(encoding="utf-8"))["scenes"] if s["type"] == kind]


def all_exist(*paths):
    return all((ROOT / p).exists() for p in paths)


def clips_done(folder, prefix, kind):
    ids = scene_ids(kind)
    return ids is not None and all((ROOT / folder / f"{prefix}_{i}.mp4").exists() for i in ids)


# (folder, script, "already done?" check)
STAGES = [
    ("01_script", "make_script.py", lambda: all_exist("01_script/script.md", "01_script/storyboard.json")),
    ("02_scene_prompts", "make_prompts.py", lambda: all_exist("02_scene_prompts/prompts.json")),
    ("03_voiceover", "make_voiceover.py", lambda: all_exist("03_voiceover/voiceover.mp3", "03_voiceover/durations.json")),
    ("04_avatar_aroll", "make_aroll.py", lambda: clips_done("04_avatar_aroll", "aroll", "aroll")),
    ("05_broll", "make_broll.py", lambda: clips_done("05_broll", "broll", "broll")),
    ("06_edit", "make_edit.py", lambda: all_exist("06_edit/edit_9x16.mp4")),
    ("07_exports", "make_exports.py", lambda: all_exist("07_exports/video_9x16.mp4", "07_exports/video_16x9.mp4")),
]


def clean():
    removed = 0
    for folder, script, _ in STAGES:
        for f in (ROOT / folder).iterdir():
            if f.is_file() and f.suffix != ".py" and f.name != ".gitkeep":
                f.unlink()
                removed += 1
    print(f"Removed {removed} generated file(s). Ready for a new brief.")


def main():
    sys.stdout.reconfigure(line_buffering=True)  # keep our lines in order with the stages' output
    if sys.argv[1:] == ["--clean"]:
        clean()
        return
    if len(sys.argv) != 2:
        print("Usage: py run.py briefs/example.md")
        sys.exit(1)
    brief = Path(sys.argv[1]).resolve()
    if not brief.exists():
        print(f"ERROR: brief not found: {sys.argv[1]}")
        sys.exit(1)

    # If 01_script was made from a different brief, stop instead of mixing two videos.
    storyboard = ROOT / "01_script" / "storyboard.json"
    if storyboard.exists():
        made_from = json.loads(storyboard.read_text(encoding="utf-8")).get("brief", "")
        if made_from and (ROOT / made_from).resolve() != brief:
            print(f"ERROR: the outputs in this repo were made from {made_from}.\n"
                  "Run  py run.py --clean  first to start a new video.")
            sys.exit(1)

    for folder, script, done in STAGES:
        if done():
            print(f"[skip] {folder} (output exists)")
            continue
        print(f"[run ] {folder}")
        args = [sys.executable, str(ROOT / folder / script)]
        if folder == "01_script":
            args.append(str(brief.relative_to(ROOT)) if brief.is_relative_to(ROOT) else str(brief))
        code = subprocess.run(args, cwd=ROOT).returncode
        if code == 2:
            print(f"Pipeline paused at {folder}. Do the step above, then run: py run.py {sys.argv[1]}")
            sys.exit(2)
        if code != 0:
            print(f"Pipeline stopped: {folder} failed (exit {code}). Fix the error above and re-run.")
            sys.exit(1)

    print("\nDone. Videos are in 07_exports/: video_9x16.mp4 and video_16x9.mp4")


if __name__ == "__main__":
    main()
