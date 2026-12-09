"""Stage 05: Higgsfield clip for each B-roll scene. Falls back to manual prompts if the API is missing or fails.

API (header "Authorization: Key <key_id>:<key_secret>"):
  POST https://api.higgsfield.ai/<model path>   {"prompt", "duration"} -> request_id
  GET  https://api.higgsfield.ai/requests/{request_id}/status
       -> status (queued|in_progress|completed|failed|nsfw|canceled), video.url

Reads:  02_scene_prompts/prompts.json, 03_voiceover/durations.json
Writes: 05_broll/broll_<id>.mp4, or 05_broll/manual_prompts.md and stops for you.
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (BROLL_DIR, PROMPTS_DIR, VOICE_DIR, NeedsUserInput, StageError,  # noqa: E402
                    check_response, download, read_json, run_stage, write_json)

API = "https://api.higgsfield.ai"
# Kling 2.5 Turbo Pro text-to-video. Takes duration 5 or 10. Change in .env if you use another model.
DEFAULT_MODEL_PATH = "/kling-video/v2.5-turbo/pro/text-to-video"
POLL_EVERY = 10
TIMEOUT = 30 * 60


def clip_length(scene_seconds):
    return 5 if scene_seconds <= 5 else 10


def generate(todo, key, durations):
    headers = {"Authorization": f"Key {key}", "Content-Type": "application/json", "Accept": "application/json"}
    model_path = os.environ.get("HIGGSFIELD_MODEL_PATH", "").strip() or DEFAULT_MODEL_PATH
    jobs_path = BROLL_DIR / "jobs.json"
    jobs = json.loads(jobs_path.read_text()) if jobs_path.exists() else {}

    for p in todo:
        if p["id"] in jobs:
            continue
        print(f"  {p['id']}: submitting to Higgsfield")
        r = requests.post(f"{API}/{model_path.lstrip('/')}", headers=headers, timeout=60,
                          json={"prompt": p["prompt"], "duration": clip_length(durations[p["id"]])})
        check_response("Higgsfield submit", r)
        jobs[p["id"]] = r.json()["request_id"]
        write_json(jobs_path, jobs)

    pending = {p["id"] for p in todo}
    start = time.time()
    while pending:
        for scene_id in sorted(pending):
            r = requests.get(f"{API}/requests/{jobs[scene_id]}/status", headers=headers, timeout=60)
            check_response("Higgsfield status", r)
            data = r.json()
            if data["status"] == "completed":
                download(data["video"]["url"], BROLL_DIR / f"broll_{scene_id}.mp4")
                print(f"  {scene_id}: done")
                pending.discard(scene_id)
            elif data["status"] in ("failed", "nsfw", "canceled"):
                jobs.pop(scene_id)
                write_json(jobs_path, jobs)
                raise StageError(f"Higgsfield {data['status']} on scene {scene_id}: {data.get('error')}")
        if pending:
            if time.time() - start > TIMEOUT:
                raise StageError(f"Higgsfield still rendering {sorted(pending)} after {TIMEOUT // 60} min.")
            print(f"  waiting on Higgsfield: {', '.join(sorted(pending))}")
            time.sleep(POLL_EVERY)


def write_manual_prompts(todo, durations, reason):
    lines = [
        "# Manual B-roll prompts",
        "",
        f"The Higgsfield API step did not finish ({reason}).",
        "Generate each clip in Higgsfield (or any video tool), save it in this folder with the exact file name,",
        "then re-run the same command. Vertical 9:16 is best; the edit crops anything else to fit.",
        "",
    ]
    for n, p in enumerate(todo, 1):
        lines += [
            f"## {n}. Scene {p['id']}  ->  save as `05_broll/broll_{p['id']}.mp4`",
            "",
            f"Length: at least {durations[p['id']]:.1f}s (voiceover for this scene). Narration: \"{p['narration']}\"",
            "",
            "```",
            p["prompt"],
            "```",
            "",
        ]
    (BROLL_DIR / "manual_prompts.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    prompts = [p for p in read_json(PROMPTS_DIR / "prompts.json") if p["type"] == "broll"]
    durations = read_json(VOICE_DIR / "durations.json")["scenes"]
    todo = [p for p in prompts if not (BROLL_DIR / f"broll_{p['id']}.mp4").exists()]
    if not todo:
        (BROLL_DIR / "manual_prompts.md").unlink(missing_ok=True)
        print("All B-roll clips are in place." if prompts else "No B-roll scenes in this storyboard.")
        return

    key = os.environ.get("HIGGSFIELD_API_KEY", "").strip()
    if not key:
        reason = "HIGGSFIELD_API_KEY is empty"
    elif ":" not in key:
        reason = "HIGGSFIELD_API_KEY must be KEY_ID:KEY_SECRET"
    else:
        try:
            generate(todo, key, durations)
            (BROLL_DIR / "manual_prompts.md").unlink(missing_ok=True)
            return
        except (StageError, requests.RequestException, KeyError, ValueError) as e:
            print(f"  Higgsfield API failed: {e}")
            reason = "the API call failed, see the error above"
        todo = [p for p in todo if not (BROLL_DIR / f"broll_{p['id']}.mp4").exists()]

    write_manual_prompts(todo, durations, reason)
    names = "\n".join(f"  - 05_broll/broll_{p['id']}.mp4" for p in todo)
    raise NeedsUserInput(
        f"Higgsfield clips missing ({reason}). Prompts are in 05_broll/manual_prompts.md.\n"
        f"Add these files, then run the same command again:\n{names}"
    )


if __name__ == "__main__":
    run_stage("05_broll", main)
