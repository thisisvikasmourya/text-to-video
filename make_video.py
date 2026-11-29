import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

from text_to_video import config, llm
from text_to_video.images import get_photos
from text_to_video.render import render
from text_to_video.voice import make_voice


def log(msg):
    print(msg, flush=True)


def main():
    p = argparse.ArgumentParser(description="Make a narrated video from a topic")
    p.add_argument("topic", nargs="?", help="what the video is about")
    p.add_argument("--format", choices=["both", "reel", "wide"], default="both")
    p.add_argument("--seconds", type=int, default=45, help="approximate length")
    p.add_argument("--lang", choices=list(config.LANGS), default="en")
    p.add_argument("--voice", help="Kokoro voice, e.g. af_heart, am_michael, hf_alpha")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--model", default=config.MODEL, help="writes the script: an Ollama model, or e.g. anthropic::MODEL")
    p.add_argument("--photo-model", default=config.PHOTO_MODEL,
                   help="chooses photos (must be able to see images)")
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--script-only", action="store_true", help="stop after writing script.json")
    p.add_argument("--resume", type=Path, help="continue from an existing output folder")
    a = p.parse_args()
    if not a.topic and not a.resume:
        p.error("give a topic, or --resume FOLDER")
    if not a.script_only and not config.UNSPLASH_KEY:
        p.error("the Unsplash key is missing: add it in Settings or .env")

    start = time.time()
    if a.resume:
        folder = a.resume
        script = json.loads((folder / "script.json").read_text())
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", a.topic.lower()).strip("-")[:40] or "video"
        folder = config.ROOT / "output" / f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"
        log(f"1/4 Writing script with {a.model}")
        script = llm.write_script(a.topic, a.seconds, a.lang, a.model)
        folder.mkdir(parents=True)
        (folder / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    log(f"  {script['title']} ({len(script['scenes'])} scenes) in {folder}")
    # Remembered so that the UI can rebuild with the same choices
    (folder / "settings.json").write_text(json.dumps({
        "format": a.format, "voice": a.voice or config.LANGS[script["lang"]][2],
        "speed": a.speed, "captions": not a.no_captions}))
    if a.script_only:
        return

    formats = ["reel", "wide"] if a.format == "both" else [a.format]
    if a.model != a.photo_model:
        llm.unload(a.model)  # make room for the photo model
    log("2/4 Finding photos")
    photos, credits = {}, []
    for f in formats:
        photos[f], c = get_photos(script, f, folder / "images", a.photo_model, log)
        credits += c
    (folder / "credits.txt").write_text("\n".join(dict.fromkeys(credits)) + "\n")
    llm.unload(a.photo_model)

    log("3/4 Making voice")
    voice = a.voice or config.LANGS[script["lang"]][2]
    voices = make_voice(script, voice, a.speed, folder / "audio", log)

    log("4/4 Rendering")
    for f in formats:
        out = folder / f"{f}.mp4"
        render(script, photos[f], voices, f, folder / "work", out, not a.no_captions, log)
        log(f"  saved {out}")
    shutil.rmtree(folder / "work", ignore_errors=True)
    log(f"Done in {time.time() - start:.0f}s")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as e:
        sys.exit(f"Network error: {e}")
    except (RuntimeError, FileNotFoundError) as e:
        sys.exit(f"Error: {e}")
