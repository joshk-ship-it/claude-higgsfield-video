"""Stage 06: FFmpeg edit. Scenes in storyboard order, each trimmed to its voiceover length,
short crossfades, full voiceover on top, burned-in captions from the script, optional quiet music.

Reads:  01_script/storyboard.json, 03_voiceover/voiceover.mp3 + durations.json,
        04_avatar_aroll/aroll_<id>.mp4, 05_broll/broll_<id>.mp4, templates/music/* (optional)
Writes: 06_edit/captions.srt, 06_edit/edit_9x16.mp4  (1080x1920 master)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (AROLL_DIR, BROLL_DIR, EDIT_DIR, TEMPLATES, VOICE_DIR, StageError,  # noqa: E402
                    ffbin, load_storyboard, read_json, run_ffmpeg, run_stage)

W, H, FPS = 1080, 1920, 30
FADE = 0.4           # crossfade length in seconds
MUSIC_VOLUME = 0.12  # background music level under the voice
WORDS_PER_CAPTION = 5
CAPTION_STYLE = ("FontName=Arial,FontSize=12,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
                 "BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=70")


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_captions(scenes, durations, pause, path):
    """Split each scene's narration into short chunks, timed by word count across its spoken part."""
    entries, start = [], 0.0
    for s in scenes:
        words = s["narration"].split()
        spoken = max(durations[s["id"]] - pause, 0.5)
        chunks = [words[i:i + WORDS_PER_CAPTION] for i in range(0, len(words), WORDS_PER_CAPTION)]
        t = start
        for chunk in chunks:
            length = spoken * len(chunk) / len(words)
            entries.append((t, t + length, " ".join(chunk)))
            t += length
        start += durations[s["id"]]
    path.write_text(
        "\n".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n" for i, (a, b, text) in enumerate(entries, 1)),
        encoding="utf-8",
    )


def find_music():
    for f in sorted((TEMPLATES / "music").glob("*")):
        if f.suffix.lower() in (".mp3", ".wav", ".m4a"):
            return f
    return None


def check_subtitles_filter():
    out = subprocess.run([ffbin("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    if " subtitles " not in out:
        raise StageError("This FFmpeg build has no 'subtitles' filter (needs libass). Install a full FFmpeg build.")


def main():
    check_subtitles_filter()
    scenes = load_storyboard()["scenes"]
    vo = read_json(VOICE_DIR / "durations.json")
    durations, pause = vo["scenes"], vo["pause"]
    voiceover = VOICE_DIR / "voiceover.mp3"
    if not voiceover.exists():
        raise StageError("Missing 03_voiceover/voiceover.mp3. Re-run stage 03.")

    clips = []
    for s in scenes:
        clip = (AROLL_DIR / f"aroll_{s['id']}.mp4") if s["type"] == "aroll" else (BROLL_DIR / f"broll_{s['id']}.mp4")
        if not clip.exists():
            raise StageError(f"Missing {clip.relative_to(clip.parents[1])} for scene {s['id']}.")
        clips.append(clip)

    n = len(scenes)
    total = sum(durations[s["id"]] for s in scenes)
    args, filters = [], []
    for i, (s, clip) in enumerate(zip(scenes, clips)):
        # Every segment except the last runs FADE longer, so the crossfade eats no voiceover time.
        length = durations[s["id"]] + (FADE if i < n - 1 else 0)
        if s["type"] == "broll":
            args += ["-stream_loop", "-1", "-i", clip]  # loop short clips
            hold = ""
        else:
            args += ["-i", clip]
            hold = "tpad=stop_mode=clone:stop_duration=5,"  # hold the last frame, never jump back
        filters.append(
            f"[{i}:v]{hold}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
            f"fps={FPS},format=yuv420p,trim=duration={length:.3f},setpts=PTS-STARTPTS,fps={FPS},settb=AVTB[v{i}]"
        )

    last, offset = "v0", 0.0
    for i in range(1, n):
        offset += durations[scenes[i - 1]["id"]]
        filters.append(f"[{last}][v{i}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{i}]")
        last = f"x{i}"

    write_captions(scenes, durations, pause, EDIT_DIR / "captions.srt")
    filters.append(f"[{last}]subtitles=captions.srt:force_style='{CAPTION_STYLE}'[vout]")

    args += ["-i", voiceover]
    music = find_music()
    if music:
        args += ["-stream_loop", "-1", "-i", music]
        fade_start = max(total - 2, 0)
        filters.append(f"[{n + 1}:a]volume={MUSIC_VOLUME},atrim=0:{total:.3f},"
                       f"afade=t=in:d=1,afade=t=out:st={fade_start:.3f}:d=2[m]")
        filters.append(f"[{n}:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]")
    else:
        filters.append(f"[{n}:a]anull[aout]")

    print(f"  editing {n} scenes, {total:.1f}s, music: {music.name if music else 'none'}")
    run_ffmpeg([*args, "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]",
                "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "edit_9x16.mp4"], cwd=EDIT_DIR)
    print("Wrote 06_edit/edit_9x16.mp4 and captions.srt.")


if __name__ == "__main__":
    run_stage("06_edit", main)
