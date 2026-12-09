"""Stage 04: HeyGen lip-synced avatar video for each A-roll scene, driven by that scene's ElevenLabs audio.

API (HeyGen v3, header x-api-key):
  POST /v3/assets            multipart "file"  -> data.asset_id
  POST /v3/videos            type=avatar, avatar_id, audio_asset_id -> data.video_id
  GET  /v3/videos/{video_id} -> data.status (pending|processing|completed|failed), data.video_url

Reads:  01_script/storyboard.json, 02_scene_prompts/prompts.json, 03_voiceover/scene_<id>.mp3
Writes: 04_avatar_aroll/aroll_<id>.mp4  (jobs.json remembers submitted videos so a re-run resumes polling)
"""
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (AROLL_DIR, PROMPTS_DIR, VOICE_DIR, StageError, check_response,  # noqa: E402
                    download, read_json, require_env, run_stage, scenes_of_type, write_json)

API = "https://api.heygen.com"
POLL_EVERY = 15  # seconds
TIMEOUT = 45 * 60  # seconds per run


def upload_audio(path, headers):
    with open(path, "rb") as f:
        r = requests.post(f"{API}/v3/assets", headers=headers,
                          files={"file": (path.name, f, "audio/mpeg")}, timeout=300)
    check_response("HeyGen upload", r)
    return r.json()["data"]["asset_id"]


def create_video(scene_id, avatar_id, asset_id, direction, headers):
    body = {
        "type": "avatar",
        "avatar_id": avatar_id,
        "audio_asset_id": asset_id,
        "aspect_ratio": "9:16",
        "resolution": "1080p",
        "title": f"aroll {scene_id}",
        "motion_prompt": direction,
    }
    r = requests.post(f"{API}/v3/videos", headers=headers, json=body, timeout=60)
    if r.status_code == 400 and "motion_prompt" in r.text:
        # Some avatar engines don't take motion prompts; the lip-sync still works without one.
        print(f"  {scene_id}: avatar does not accept motion_prompt, sending without it")
        body.pop("motion_prompt")
        r = requests.post(f"{API}/v3/videos", headers=headers, json=body, timeout=60)
    check_response("HeyGen create video", r)
    return r.json()["data"]["video_id"]


def main():
    scenes = scenes_of_type("aroll")
    todo = [s for s in scenes if not (AROLL_DIR / f"aroll_{s['id']}.mp4").exists()]
    if not todo:
        print("All A-roll clips already exist." if scenes else "No A-roll scenes in this storyboard.")
        return

    env = require_env("HEYGEN_API_KEY", "HEYGEN_AVATAR_ID")
    headers = {"x-api-key": env["HEYGEN_API_KEY"], "Accept": "application/json"}
    directions = {p["id"]: p["prompt"] for p in read_json(PROMPTS_DIR / "prompts.json")}
    jobs_path = AROLL_DIR / "jobs.json"
    jobs = json.loads(jobs_path.read_text()) if jobs_path.exists() else {}

    for s in todo:
        if s["id"] in jobs:
            continue
        audio = VOICE_DIR / f"scene_{s['id']}.mp3"
        if not audio.exists():
            raise StageError(f"Missing {audio.name} in 03_voiceover. Re-run stage 03.")
        print(f"  {s['id']}: uploading audio and creating avatar video")
        asset_id = upload_audio(audio, headers)
        jobs[s["id"]] = create_video(s["id"], env["HEYGEN_AVATAR_ID"], asset_id, directions.get(s["id"], ""), headers)
        write_json(jobs_path, jobs)

    pending = {s["id"] for s in todo}
    start = time.time()
    while pending:
        for scene_id in sorted(pending):
            r = requests.get(f"{API}/v3/videos/{jobs[scene_id]}", headers=headers, timeout=60)
            check_response("HeyGen video status", r)
            data = r.json()["data"]
            if data["status"] == "completed":
                download(data["video_url"], AROLL_DIR / f"aroll_{scene_id}.mp4")
                print(f"  {scene_id}: done")
                pending.discard(scene_id)
            elif data["status"] == "failed":
                jobs.pop(scene_id)  # so the next run submits it again
                write_json(jobs_path, jobs)
                raise StageError(f"HeyGen failed scene {scene_id}: "
                                 f"{data.get('failure_code')} {data.get('failure_message')}")
        if pending:
            if time.time() - start > TIMEOUT:
                raise StageError(f"HeyGen still rendering {sorted(pending)} after {TIMEOUT // 60} min. "
                                 "Re-run later: it resumes the same jobs.")
            print(f"  waiting on HeyGen: {', '.join(sorted(pending))}")
            time.sleep(POLL_EVERY)

    print(f"Wrote {len(todo)} A-roll clip(s).")


if __name__ == "__main__":
    run_stage("04_avatar_aroll", main)
