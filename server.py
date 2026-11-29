"""Local web server for the UI. Listens on this Mac only."""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

import dotenv
import numpy as np
import requests
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from text_to_video import config, llm, providers
from text_to_video.images import photo_path

OUTPUT = config.ROOT / "output"
ENV = config.ROOT / ".env"
DIST = config.ROOT / "ui" / "dist"
PORT = 8787
OUTPUT.mkdir(exist_ok=True)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def only_our_page(request, call_next):
    # Other websites cannot send this header here without permission
    if request.method not in ("GET", "HEAD") and request.headers.get("x-text-to-video") != "1":
        return JSONResponse({"detail": "Forbidden"}, 403)
    return await call_next(request)


def project_dir(pid):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", pid) or pid.startswith("."):
        raise HTTPException(404, "Not found")
    folder = OUTPUT / pid
    if not (folder / "script.json").is_file():
        raise HTTPException(404, "Not found")
    return folder


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def media(folder, path):
    if not path.is_file():
        return None
    return f"/media/{folder.name}/{path.relative_to(folder)}?v={int(path.stat().st_mtime)}"


def describe(folder):
    script = json.loads((folder / "script.json").read_text())
    scenes, thumb = [], None
    for n, s in enumerate(script["scenes"], 1):
        photos = {f: media(folder, photo_path(folder / "images", f, n, s)) for f in config.FORMATS}
        thumb = thumb or photos["wide"] or photos["reel"]
        scenes.append({**s, "photos": photos})
    videos = {f: media(folder, folder / f"{f}.mp4") for f in config.FORMATS}
    made = [f for f in videos if videos[f]]
    return {
        "id": folder.name, "title": script["title"], "lang": script["lang"], "scenes": scenes,
        "thumb": thumb, "created": folder.stat().st_birthtime,
        "videos": videos,
        "settings": {"format": made[0] if len(made) == 1 else "both", "voice": config.LANGS[script["lang"]][2], "speed": 1.0,
                     "captions": True, **read_json(folder / "settings.json", {})},
        "credits": (folder / "credits.txt").read_text() if (folder / "credits.txt").exists() else "",
    }


# ---------- jobs: one at a time ----------
class Job:
    def __init__(self, args, title, project=None):
        self.title, self.project = title, project
        self.lines, self.state, self.started = [], "running", time.time()
        self.ended = None
        self.process = subprocess.Popen(
            [sys.executable, "-u", "make_video.py", *args], cwd=config.ROOT, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            line = line.rstrip()
            self.lines.append(line)
            found = re.search(r"\(\d+ scenes\) in (.+)$", line)
            if found:
                self.project = os.path.basename(found[1])
        code = self.process.wait()
        self.ended = time.time()
        if self.state == "running":
            self.state = "done" if code == 0 else "failed"

    def cancel(self):
        if self.state == "running":
            self.state = "cancelled"
            try:  # also stops ffmpeg
                os.killpg(self.process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def view(self):
        return {"title": self.title, "project": self.project, "state": self.state,
                "lines": self.lines[-200:], "seconds": (self.ended or time.time()) - self.started}


job = None
lock = threading.Lock()


def start(args, title, project=None):
    global job
    with lock:
        if job and job.process.poll() is None:
            raise HTTPException(409, "A video is already being made")
        job = Job(args, title, project)
        return job.view()


class Settings(BaseModel):
    format: Literal["both", "reel", "wide"] = "both"
    voice: str = Field(pattern=r"^[a-z]{2}_[a-z0-9]+$")
    speed: float = Field(1.0, ge=0.5, le=2)
    captions: bool = True

    def args(self):
        return [f"--format={self.format}", f"--voice={self.voice}", f"--speed={self.speed}",
                *([] if self.captions else ["--no-captions"])]


class NewVideo(Settings):
    topic: str = Field(min_length=2, max_length=500)
    seconds: int = Field(45, ge=15, le=90)
    lang: Literal["en", "hi"] = "en"
    script_only: bool = False


class Scene(BaseModel):
    narration: str = Field(min_length=1, max_length=2000)
    image_query: str = Field(min_length=1, max_length=100)


class Script(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    scenes: list[Scene] = Field(min_length=1, max_length=20)


@app.get("/api/status")
def status():
    refs = [config.MODEL, config.PHOTO_MODEL]
    local = {name for p, name in map(providers.split, refs) if p == "ollama"}
    services = list(dict.fromkeys(service_name(r) for r in refs))
    note, ok = " + ".join(services), True
    if local:
        try:
            tags = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=3).json()
            if not local <= {m["name"] for m in tags["models"]}:
                note, ok = "Model not installed", False
        except (requests.RequestException, ValueError, KeyError):
            note, ok = "Ollama not running", False
    for r in refs:
        provider = providers.split(r)[0]
        if provider in providers.PROVIDERS and not providers.connected(provider):
            note, ok = f"{service_name(r)} needs a key", False
    try:
        with np.load(config.KOKORO_VOICES) as f:
            voices = sorted(f.files)
    except OSError:
        voices = []
    return {"ai": ok, "ai_note": note, "script_model": providers.split(config.MODEL)[1],
            "photo_model": providers.split(config.PHOTO_MODEL)[1],
            "online": list(dict.fromkeys(service_name(r) for r in refs
                                         if providers.split(r)[0] != "ollama")),
            "unsplash": bool(config.UNSPLASH_KEY), "voices": voices,
            "defaults": {k: v[2] for k, v in config.LANGS.items()}}


def service_name(ref):
    provider = providers.split(ref)[0]
    return providers.PROVIDERS.get(provider, {}).get("name", "Ollama")


# ---------- settings, kept in .env ----------
def save_env(name, value):
    if not ENV.exists():
        ENV.touch(mode=0o600)
    dotenv.set_key(ENV, name, value, quote_mode="never")
    ENV.chmod(0o600)
    os.environ[name] = value  # for the jobs started from here


def installed_models():
    try:
        tags = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5).json()["models"]
        out = []
        for m in tags:
            info = requests.post(f"{config.OLLAMA_URL}/api/show", timeout=10,
                                 json={"model": m["name"]}).json()
            can = info.get("capabilities") or []
            if "completion" in can:
                where = "cloud" if m.get("remote_host") else f"{m['size'] / 1e9:.1f} GB"
                out.append({"ref": m["name"], "provider": "ollama", "vision": "vision" in can,
                            "label": f"{m['name'].split('/')[-1]} · {where}",
                            "cloud": bool(m.get("remote_host"))})
        return out
    except (requests.RequestException, ValueError, KeyError):
        raise HTTPException(503, "Ollama is not running. Start it and try again")


def drop_env(name):
    if ENV.exists() and dotenv.dotenv_values(ENV).get(name) is not None:
        dotenv.unset_key(ENV, name, quote_mode="never")
        ENV.chmod(0o600)
    os.environ.pop(name, None)


online_cache = {}  # provider: (time, models)


def online_models(provider):
    """(models, error). Lists are kept for ten minutes."""
    when, models = online_cache.get(provider, (0, None))
    if models is None or time.time() - when > 600:
        try:
            models = providers.list_models(
                provider, providers.get_key(provider), providers.get_url(provider))
        except providers.ModelError as e:
            return [], str(e)
        online_cache[provider] = (time.time(), models)
    return models, ""


class Provider(BaseModel):
    key: str = ""
    url: str = ""


class Models(BaseModel):
    script_model: str
    photo_model: str


class Model(BaseModel):
    model: str
    vision: bool = False


class Key(BaseModel):
    key: str


@app.get("/api/settings")
def get_settings():
    active = [p for p in providers.PROVIDERS if providers.connected(p)]
    with ThreadPoolExecutor(8) as pool:
        lists = dict(zip(active, pool.map(online_models, active)))
    try:
        models, error = installed_models(), ""
    except HTTPException as e:
        models, error = [], e.detail
    for p, (found, _) in lists.items():
        models += [{"ref": f"{p}::{m['id']}", "label": m["label"], "vision": m["vision"],
                    "provider": p} for m in found]
    services = []
    for pid, p in providers.PROVIDERS.items():
        key = providers.get_key(pid)
        services.append({"id": pid, "name": p["name"], "keys": p["keys"],
                         "connected": pid in active, "url": providers.get_url(pid) if pid == "custom" else "",
                         "key_end": key[-4:] if len(key) > 12 else "",
                         "error": lists[pid][1] if pid in lists else ""})
    key = config.UNSPLASH_KEY
    return {"models": models, "ollama_error": error, "providers": services,
            "script_model": config.MODEL, "photo_model": config.PHOTO_MODEL,
            "key_end": key[-4:] if len(key) > 12 else ""}


def check_model(ref, vision):
    provider, name = providers.split(ref)
    if provider == "ollama":
        known = {m["ref"]: m for m in installed_models()}
        if ref not in known:
            raise HTTPException(400, f"{name} is not installed")
        found = known[ref]
    else:
        if provider not in providers.PROVIDERS or not re.fullmatch(r"[A-Za-z0-9._:/@+-]{1,150}", name):
            raise HTTPException(400, "That is not a valid model ID")
        if not providers.connected(provider):
            raise HTTPException(400, f"{service_name(ref)} is not connected")
        found = next((m for m in online_models(provider)[0] if m["id"] == name), {"vision": None})
    if vision and found["vision"] is False:
        raise HTTPException(400, f"{name} cannot see images")


@app.put("/api/settings/models")
def set_models(body: Models):
    check_model(body.script_model, False)
    check_model(body.photo_model, True)
    save_env("OLLAMA_MODEL", body.script_model)
    save_env("OLLAMA_PHOTO_MODEL", body.photo_model)
    config.MODEL, config.PHOTO_MODEL = body.script_model, body.photo_model
    return {"ok": True}


@app.post("/api/settings/test-model")
def test_model(body: Model):
    check_model(body.model, body.vision)
    if providers.split(body.model)[0] == "ollama" and job and job.process.poll() is None:
        raise HTTPException(409, "Wait until the current video is finished")
    prompt, pictures = "Reply with one word: ready", []
    if body.vision:
        from io import BytesIO

        from PIL import Image
        picture = BytesIO()
        Image.new("RGB", (256, 256), (230, 0, 0)).save(picture, "JPEG")
        prompt = "What color is this image? Reply with one English word."
        pictures = [picture.getvalue()]
    began = time.time()
    try:
        reply = llm.chat(prompt, pictures, model=body.model, temperature=0)
    except RuntimeError as e:
        raise HTTPException(502, str(e)[:400])
    except requests.RequestException:
        raise HTTPException(502, "The model did not answer in time")
    if body.vision and "red" not in reply.lower():
        raise HTTPException(502, f"{providers.split(body.model)[1]} could not see the test image")
    return {"seconds": time.time() - began}


@app.put("/api/settings/providers/{pid}")
def set_provider(pid: str, body: Provider):
    if pid not in providers.PROVIDERS:
        raise HTTPException(404, "Unknown service")
    key = body.key.strip()
    if not (pid == "custom" and not key) and not re.fullmatch(r"[A-Za-z0-9._~+/=:-]{8,400}", key):
        raise HTTPException(400, "That does not look like an API key")
    try:
        url = providers.clean_url(body.url) if pid == "custom" else providers.get_url(pid)
        # Never send the stored key to a new address: the key must be typed with it
        models = providers.list_models(pid, key, url)
    except providers.ModelError as e:
        raise HTTPException(400, f"{e}. Nothing was changed")
    if pid == "custom":
        save_env(providers.URL_NAME, url)
    if key:
        save_env(providers.key_name(pid), key)
    else:
        drop_env(providers.key_name(pid))
    online_cache[pid] = (time.time(), models)
    return {"models": len(models)}


@app.delete("/api/settings/providers/{pid}")
def remove_provider(pid: str):
    if pid not in providers.PROVIDERS:
        raise HTTPException(404, "Unknown service")
    if pid in (providers.split(config.MODEL)[0], providers.split(config.PHOTO_MODEL)[0]):
        raise HTTPException(409, "This service is in use. Choose and save another model first")
    drop_env(providers.key_name(pid))
    if pid == "custom":
        drop_env(providers.URL_NAME)
    online_cache.pop(pid, None)
    return {"ok": True}


@app.put("/api/settings/key")
def set_key(body: Key):
    key = body.key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", key):
        raise HTTPException(400, "That does not look like an Unsplash Access Key")
    try:
        r = requests.get("https://api.unsplash.com/photos", params={"per_page": 1}, timeout=15,
                         headers={"Authorization": f"Client-ID {key}", "Accept-Version": "v1"})
    except requests.RequestException:
        raise HTTPException(502, "Could not reach Unsplash, so the key was not changed")
    if r.status_code == 401:
        raise HTTPException(400, "Unsplash rejected this key, so it was not changed")
    # 403 and 429 mean a valid key that has used up its hour
    if not r.ok and r.status_code not in (403, 429):
        raise HTTPException(502, f"Unsplash answered {r.status_code}, so the key was not changed")
    save_env("UNSPLASH_ACCESS_KEY", key)
    config.UNSPLASH_KEY = key
    return {"key_end": key[-4:], "left": r.headers.get("x-ratelimit-remaining")}


@app.get("/api/projects")
def projects():
    out = []
    for p in sorted(OUTPUT.iterdir(), reverse=True):
        if (p / "script.json").is_file():
            try:
                d = describe(p)
            except (ValueError, KeyError, TypeError):
                continue
            out.append({k: d[k] for k in ("id", "title", "thumb", "videos", "created", "lang")})
    return out


@app.get("/api/projects/{pid}")
def project(pid: str):
    return describe(project_dir(pid))


@app.put("/api/projects/{pid}/script")
def save_script(pid: str, body: Script):
    path = project_dir(pid) / "script.json"
    script = {**json.loads(path.read_text()), **body.model_dump()}
    path.write_text(json.dumps(script, indent=2, ensure_ascii=False))
    return {"ok": True}


@app.post("/api/projects/{pid}/build")
def build(pid: str, body: Settings):
    folder = project_dir(pid)
    title = json.loads((folder / "script.json").read_text())["title"]
    return start([f"--resume={folder}", *body.args()], title, pid)


@app.post("/api/projects/{pid}/reveal")
def reveal(pid: str):
    subprocess.run(["open", str(project_dir(pid))], check=False)
    return {"ok": True}


@app.post("/api/videos")
def new_video(body: NewVideo):
    args = [*body.args(), f"--seconds={body.seconds}", f"--lang={body.lang}"]
    if body.script_only:
        args.append("--script-only")
    return start([*args, "--", body.topic], body.topic)


@app.get("/api/job")
def get_job():
    return job.view() if job else None


@app.delete("/api/job")
def cancel_job():
    if job:
        job.cancel()
    return {"ok": True}


@app.get("/media/{pid}/{name:path}")
def get_media(pid: str, name: str):
    folder = project_dir(pid).resolve()
    path = (folder / name).resolve()
    if not path.is_relative_to(folder) or path.suffix not in (".mp4", ".jpg") or not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path)


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True))

if __name__ == "__main__":
    print(f"Text to Video: http://localhost:{PORT}")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
