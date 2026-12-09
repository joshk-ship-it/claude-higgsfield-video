"""Stage 03: ElevenLabs text-to-speech, one file per scene plus the full voiceover.

API: POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}  (header xi-api-key)

Reads:  01_script/storyboard.json
Writes: 03_voiceover/scene_<id>.mp3, 03_voiceover/voiceover.mp3, 03_voiceover/durations.json
"""
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (VOICE_DIR, check_response, load_storyboard, media_duration,  # noqa: E402
                    require_env, run_ffmpeg, run_stage, write_json)

TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
PAUSE = 0.35  # seconds of silence after each scene's line, so lines don't run together


def tts(text, voice_id, api_key, dest):
    r = requests.post(
        TTS_URL.format(voice_id=voice_id),
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        json={
            "text": text,
            "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "").strip() or "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
        },
        timeout=120,
    )
    check_response("ElevenLabs", r)
    dest.write_bytes(r.content)


def main():
    env = require_env("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID")
    scenes = load_storyboard()["scenes"]
    durations = {}

    for scene in scenes:
        out = VOICE_DIR / f"scene_{scene['id']}.mp3"
        if not out.exists():
            raw = VOICE_DIR / f"scene_{scene['id']}.raw.mp3"
            print(f"  {scene['id']}: generating speech")
            tts(scene["narration"].strip(), env["ELEVENLABS_VOICE_ID"], env["ELEVENLABS_API_KEY"], raw)
            # Add the short pause and normalise to one format so the concat is sample-accurate.
            run_ffmpeg(["-i", raw, "-af", f"apad=pad_dur={PAUSE}", "-ar", "44100", "-ac", "2",
                        "-c:a", "libmp3lame", "-b:a", "192k", out])
            raw.unlink()
        durations[scene["id"]] = round(media_duration(out), 3)
        print(f"  {scene['id']}: {durations[scene['id']]:.2f}s")

    # Full voiceover = scene files back to back, each cut/padded to its measured length,
    # so every scene starts exactly where the edit and the captions expect it.
    inputs, parts = [], []
    for i, scene in enumerate(scenes):
        d = durations[scene["id"]]
        inputs += ["-i", f"scene_{scene['id']}.mp3"]
        parts.append(f"[{i}:a]atrim=0:{d},apad=whole_dur={d}[a{i}]")
    mix = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(len(scenes))) + \
        f"concat=n={len(scenes)}:v=0:a=1[out]"
    run_ffmpeg([*inputs, "-filter_complex", mix, "-map", "[out]",
                "-c:a", "libmp3lame", "-b:a", "192k", "voiceover.mp3"], cwd=VOICE_DIR)

    write_json(VOICE_DIR / "durations.json", {"pause": PAUSE, "scenes": durations})
    print(f"Wrote voiceover.mp3 ({sum(durations.values()):.1f}s) and durations.json.")


if __name__ == "__main__":
    run_stage("03_voiceover", main)
