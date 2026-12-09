"""Shared helpers for every stage: paths, .env, templates, Claude, FFmpeg, HTTP."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
SCRIPT_DIR = ROOT / "01_script"
PROMPTS_DIR = ROOT / "02_scene_prompts"
VOICE_DIR = ROOT / "03_voiceover"
AROLL_DIR = ROOT / "04_avatar_aroll"
BROLL_DIR = ROOT / "05_broll"
EDIT_DIR = ROOT / "06_edit"
EXPORT_DIR = ROOT / "07_exports"

# The latest Sonnet. Override with CLAUDE_MODEL in .env.
DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"

# Exit codes run.py understands.
EXIT_ERROR = 1
EXIT_NEEDS_USER = 2


class StageError(Exception):
    """Stops the pipeline with a clear error."""


class NeedsUserInput(Exception):
    """Stops the pipeline because the user has to do something, then re-run."""


def load_env():
    from dotenv import load_dotenv

    # Values already in the environment (e.g. GitHub secrets) win over .env.
    load_dotenv(ROOT / ".env", override=False)


def require_env(*names):
    missing = [n for n in names if not os.environ.get(n, "").strip()]
    if missing:
        raise StageError(
            f"Missing {', '.join(missing)}. Add {'it' if len(missing) == 1 else 'them'} to .env "
            "(see .env.example)."
        )
    return {n: os.environ[n].strip() for n in names}


def read_template(name):
    path = TEMPLATES / name
    if not path.exists():
        raise StageError(f"Template not found: templates/{name}")
    return path.read_text(encoding="utf-8")


def fill(template, **values):
    """Replace {{name}} placeholders. Plain replace, so JSON braces in templates are safe."""
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def read_json(path):
    path = Path(path)
    if not path.exists():
        raise StageError(f"Missing {path.relative_to(ROOT)}. Run the earlier stage first.")
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_storyboard():
    return read_json(SCRIPT_DIR / "storyboard.json")


def scenes_of_type(kind):
    return [s for s in load_storyboard()["scenes"] if s["type"] == kind]


# ---------- Claude ----------

def claude_json(prompt, schema, max_tokens=16000):
    """One Claude call that must return JSON matching `schema` (structured outputs)."""
    import anthropic

    require_env("ANTHROPIC_API_KEY")
    model = os.environ.get("CLAUDE_MODEL", "").strip() or DEFAULT_CLAUDE_MODEL
    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            # If a safety classifier declines, the API retries on its recommended fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError:
        raise StageError("Anthropic rejected ANTHROPIC_API_KEY. Check the key in .env.")
    except anthropic.PermissionDeniedError as e:
        raise StageError(f"Anthropic denied the request: {e.message}")
    except anthropic.NotFoundError:
        raise StageError(f"Anthropic does not know model '{model}'. Check CLAUDE_MODEL in .env.")
    except anthropic.RateLimitError:
        raise StageError("Anthropic rate limit hit (after retries). Wait a minute and re-run.")
    except anthropic.APIStatusError as e:
        raise StageError(f"Anthropic API error {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        raise StageError("Could not reach the Anthropic API. Check your internet connection.")

    if response.stop_reason == "refusal":
        raise StageError("Claude declined this request. Rephrase the brief and re-run.")
    if response.stop_reason == "max_tokens":
        raise StageError("Claude's answer was cut off (max_tokens). Shorten the brief and re-run.")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if not text:
        raise StageError("Claude returned no text.")
    return json.loads(text)


# ---------- FFmpeg ----------

def ffbin(name):
    path = shutil.which(name)
    if not path:
        raise StageError(f"{name} not found. Install FFmpeg (it includes {name}) and make sure it is on PATH.")
    return path


def run_ffmpeg(args, cwd=None):
    """Run FFmpeg. The last arg is the output file: it is written to a temp name and only
    renamed on success, so a failed run never leaves a half-written file that looks done."""
    args = [str(a) for a in args]
    out = Path(cwd or ".") / args[-1]
    tmp = out.with_name(out.stem + ".part" + out.suffix)
    cmd = [ffbin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", *args[:-1], str(tmp)]
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise StageError("FFmpeg failed:\n" + result.stderr.strip()[-2000:])
    tmp.replace(out)


def media_duration(path):
    cmd = [ffbin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return float(result.stdout.strip())
    except ValueError:
        raise StageError(f"Could not read the duration of {path}")


# ---------- HTTP ----------

def check_response(provider, response):
    """Raise a readable error. Never echoes request headers, so keys are never printed."""
    if response.ok:
        return
    body = response.text.strip().replace("\n", " ")[:600]
    raise StageError(f"{provider} API error {response.status_code}: {body}")


def download(url, dest):
    import requests

    with requests.get(url, stream=True, timeout=300) as r:
        check_response("Download", r)
        tmp = Path(str(dest) + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
        tmp.replace(dest)


# ---------- Entry point ----------

def run_stage(name, fn):
    """Wrap a stage's main() so errors print cleanly and set the exit code run.py reads."""
    load_env()
    try:
        fn()
    except NeedsUserInput as e:
        print(f"\n>>> {name} needs your input:\n{e}\n")
        sys.exit(EXIT_NEEDS_USER)
    except StageError as e:
        print(f"\nERROR in {name}: {e}\n")
        sys.exit(EXIT_ERROR)
