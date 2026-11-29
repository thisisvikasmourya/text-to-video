import hashlib
import json

import requests

from .config import FORMATS, UNSPLASH_KEY
from .llm import choose_photo
from .providers import ModelError

API = "https://api.unsplash.com"
CANDIDATES = 5


def _get(url, **params):
    r = requests.get(url, params=params, timeout=30, headers={
        "Authorization": f"Client-ID {UNSPLASH_KEY}", "Accept-Version": "v1"})
    if r.status_code == 401:
        raise RuntimeError("Unsplash rejected the key: change it in Settings or .env")
    if r.status_code in (403, 429):
        raise RuntimeError("Unsplash limit reached (50 requests an hour). Finished photos are kept: open the project later and press Make Video")
    r.raise_for_status()
    return r.json()


def _file(url):
    r = requests.get(url, timeout=90)
    r.raise_for_status()
    return r.content


def _search(query, orientation):
    words = query.split()
    for q in dict.fromkeys([query, " ".join(words[:2]), words[0]]):  # broaden if empty
        found = _get(f"{API}/search/photos", query=q, orientation=orientation,
                     per_page=CANDIDATES + 5, content_filter="high")["results"]
        if found:
            return found
    raise RuntimeError(f"No Unsplash photos found for '{query}'")


def photo_path(folder, fmt, n, scene):
    key = f"{scene['image_query']}|{scene['narration']}"
    tag = hashlib.sha1(key.encode()).hexdigest()[:8]
    return folder / f"{fmt}-{n:02d}-{tag}.jpg"


def get_photos(script, fmt, folder, model, log):
    """Download one photo per scene. Photos already in folder are reused."""
    w, h, orientation = FORMATS[fmt]
    folder.mkdir(parents=True, exist_ok=True)
    paths, credits, used = [], [], set()
    for n, scene in enumerate(script["scenes"], 1):
        path = photo_path(folder, fmt, n, scene)
        meta = path.with_suffix(".json")
        if not (path.exists() and meta.exists()):
            found = _search(scene["image_query"], orientation)
            options = ([p for p in found if p["id"] not in used] or found)[:CANDIDATES]
            pick, reason = 0, "only option"
            if len(options) > 1:
                try:
                    thumbs = [_file(p["urls"]["small"]) for p in options]
                    pick, reason = choose_photo(
                        scene["narration"], scene["image_query"], thumbs, model)
                except ModelError:
                    raise
                except (RuntimeError, requests.RequestException) as e:
                    pick, reason = 0, f"using the first result ({e})"
            photo = options[pick]
            # Unsplash API rules: report each download through this endpoint
            _get(photo["links"]["download_location"])
            raw = photo["urls"]["raw"]
            path.write_bytes(_file(
                f"{raw}&w={w * 3 // 2}&h={h * 3 // 2}&fit=crop&crop=entropy&fm=jpg&q=85"))
            meta.write_text(json.dumps({
                "id": photo["id"], "by": photo["user"]["name"],
                "profile": photo["user"]["links"]["html"],
                "url": photo["links"]["html"]}, ensure_ascii=False))
            log(f"  {fmt} {n}: '{scene['image_query']}' -> photo {pick + 1}/{len(options)}: {reason}")
        info = json.loads(meta.read_text())
        used.add(info["id"])
        paths.append(path)
        credits.append(f"Photo by {info['by']} ({info['profile']}) on Unsplash: {info['url']}")
    return paths, credits
