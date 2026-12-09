"""Stage 07: final exports.

Reads:  06_edit/edit_9x16.mp4
Writes: 07_exports/video_9x16.mp4  (1080x1920, Reels / TikTok / Shorts)
        07_exports/video_16x9.mp4  (1920x1080, YouTube: the vertical edit centred on a blurred fill)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import EDIT_DIR, EXPORT_DIR, StageError, run_ffmpeg, run_stage  # noqa: E402


def main():
    master = EDIT_DIR / "edit_9x16.mp4"
    if not master.exists():
        raise StageError("Missing 06_edit/edit_9x16.mp4. Re-run stage 06.")

    run_ffmpeg(["-i", master, "-c", "copy", "-movflags", "+faststart", EXPORT_DIR / "video_9x16.mp4"])
    print("  wrote video_9x16.mp4 (1080x1920)")

    wide = ("[0:v]split[a][b];"
            "[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=30:2,eq=brightness=-0.08[bg];"
            "[b]scale=-2:1080[fg];"
            "[bg][fg]overlay=(W-w)/2:0,setsar=1,format=yuv420p[v]")
    run_ffmpeg(["-i", master, "-filter_complex", wide, "-map", "[v]", "-map", "0:a",
                "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "copy",
                "-movflags", "+faststart", EXPORT_DIR / "video_16x9.mp4"])
    print("  wrote video_16x9.mp4 (1920x1080)")


if __name__ == "__main__":
    run_stage("07_exports", main)
