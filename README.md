# claude-higgsfield-video

Turns a short brief (topic, audience, tone) into a finished short video: a 1080x1920 cut for Reels, TikTok and Shorts, and a 1920x1080 cut for YouTube. One command runs every stage.

```
topic → script → prompts → voice → avatar → b-roll → edit → exports
brief   01_script  02_scene_prompts  03_voiceover  04_avatar_aroll  05_broll  06_edit  07_exports
        Claude     Claude            ElevenLabs    HeyGen           Higgsfield FFmpeg  FFmpeg
```

| Stage | Reads | Writes |
|---|---|---|
| `briefs/` | your brief | – |
| `01_script/` | brief + `templates/script_prompt.md` | `script.md`, `storyboard.json` (scenes: id, duration, narration, type `aroll`/`broll`, visual) |
| `02_scene_prompts/` | storyboard + `templates/scene_prompt.md` + `character_sheet.md` | `prompts.json` (HeyGen direction for A-roll, cinematic Higgsfield prompt + character sheet for B-roll) |
| `03_voiceover/` | storyboard | `scene_<id>.mp3`, `voiceover.mp3`, `durations.json` |
| `04_avatar_aroll/` | scene audio | `aroll_<id>.mp4` (HeyGen avatar lip-synced to the ElevenLabs audio) |
| `05_broll/` | B-roll prompts | `broll_<id>.mp4`, or `manual_prompts.md` (see below) |
| `06_edit/` | all of the above + `templates/music/` | `edit_9x16.mp4`, `captions.srt` |
| `07_exports/` | the edit | `video_9x16.mp4`, `video_16x9.mp4` |

Each stage skips itself if its output already exists, so a re-run picks up where the last one stopped. If a stage fails, the run stops and prints the error.

## Setup

Needs Python 3.10+ and FFmpeg (with libass, which standard builds include).

```bash
pip install -r requirements.txt
cp .env.example .env      # then fill in the keys
```

| Key | Where it comes from |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com. The model is `claude-sonnet-5-5`; override with `CLAUDE_MODEL`. |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | ElevenLabs. Copy the voice ID from the voice's page. |
| `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID` | HeyGen API settings, plus the ID of an avatar or avatar look in your account. |
| `HIGGSFIELD_API_KEY` | Higgsfield API console, written as `KEY_ID:KEY_SECRET`. Leave it empty to use the manual fallback. |

Optional: put one royalty-free track in `templates/music/` for quiet background music.

## Run

```bash
py run.py briefs/example.md        # Windows; use python3 on Mac/Linux
```

The finished videos land in `07_exports/`. To make a video from a new brief, clear the old outputs first:

```bash
py run.py --clean
py run.py briefs/my-new-brief.md
```

To redo one stage, delete its output files and run again. The stages after it only re-run if you delete their outputs too.

Change the look and voice in `templates/` (script prompt, scene prompt, character sheet, brand style). No prompt text is hardcoded in the scripts.

## Higgsfield manual fallback

If `HIGGSFIELD_API_KEY` is empty, or a Higgsfield call fails, stage 05:

1. writes `05_broll/manual_prompts.md`, which has every B-roll prompt numbered by scene, the file name to save it as, and the length it needs to be;
2. stops the run (exit code 2) and lists the missing files.

Generate those clips in Higgsfield's app (or any video tool), save them as `05_broll/broll_<scene_id>.mp4`, and run the same command again. The run skips the finished stages and continues to the edit. Any aspect ratio works (the edit crops to fit), and short clips loop to fill the scene.

The API path uses Kling 2.5 Turbo Pro text-to-video (`/kling-video/v2.5-turbo/pro/text-to-video`, 5 or 10 second clips). To use another Higgsfield model, set `HIGGSFIELD_MODEL_PATH`. Check that model's request fields, because `make_broll.py` sends `prompt` and `duration`.

## GitHub Action

`.github/workflows/render.yml` runs the pipeline on demand: **Actions → Render video → Run workflow**, then give it a brief path. Add the six keys above as repository secrets first. The videos are uploaded as the `exports` artifact. In CI the manual fallback can't wait for you, so a Higgsfield failure ends the run and uploads `manual_prompts.md` as the `manual-broll-prompts` artifact.
