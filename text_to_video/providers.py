"""Online AI services. A model is named "provider::model"; no prefix means Ollama."""
import base64
import os
import re
import time
from urllib.parse import urlsplit

import requests

# kind is the request format. "openai" is also spoken by most other services.
PROVIDERS = {
    "anthropic": {"name": "Claude", "kind": "anthropic", "url": "https://api.anthropic.com/v1",
                  "keys": "https://console.anthropic.com/settings/keys"},
    "openai": {"name": "OpenAI", "kind": "openai", "url": "https://api.openai.com/v1",
               "keys": "https://platform.openai.com/api-keys"},
    "gemini": {"name": "Gemini", "kind": "openai", "keys": "https://aistudio.google.com/apikey",
               "url": "https://generativelanguage.googleapis.com/v1beta/openai"},
    "openrouter": {"name": "OpenRouter", "kind": "openai", "url": "https://openrouter.ai/api/v1",
                   "keys": "https://openrouter.ai/keys"},
    "custom": {"name": "Other service", "kind": "openai", "url": "", "keys": ""},
}


class ModelError(RuntimeError):
    """A problem that will not fix itself, such as a wrong key. Stops the video."""


def split(ref):
    provider, sep, model = ref.partition("::")
    return (provider, model) if sep else ("ollama", ref)


# Own names, so that a key exported in the shell for another program is never used
def key_name(provider):
    return f"TEXT_TO_VIDEO_{provider.upper()}_KEY"


URL_NAME = "TEXT_TO_VIDEO_CUSTOM_URL"


def get_key(provider):
    return os.environ.get(key_name(provider), "")


def get_url(provider):
    return os.environ.get(URL_NAME, "") if provider == "custom" else PROVIDERS[provider]["url"]


def connected(provider):
    return bool(get_url(provider) if provider == "custom" else get_key(provider))


def clean_url(url):
    """Keys may only travel encrypted, or to this Mac."""
    url = url.strip().rstrip("/")
    url = re.sub(r"/chat/completions$", "", url)
    try:
        p = urlsplit(url)
        local = p.hostname in ("localhost", "127.0.0.1")
        ok = p.hostname and (p.scheme == "https" or (p.scheme == "http" and local))
        _ = p.port
    except ValueError:
        ok = False
    if not ok or not re.fullmatch(r"https?://[A-Za-z0-9._:/~-]{3,300}", url):
        raise ModelError("The address must start with https:// (or http://localhost)")
    return url


def _headers(provider, key):
    if PROVIDERS[provider]["kind"] == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _problem(provider, r, key):
    name = PROVIDERS[provider]["name"]
    try:
        data = r.json()
        data = data[0] if isinstance(data, list) else data  # Gemini wraps errors in a list
        err = data.get("error", data)
        text = err.get("message", "") if isinstance(err, dict) else str(err)
    except (ValueError, AttributeError, IndexError):
        text = r.text
    text = text.replace(key, "...") if key else text
    return f"{name} answered {r.status_code}: {text.strip()[:250]}"


def list_models(provider, key, url):
    """Models of a service. Also proves that the key works."""
    name, head = PROVIDERS[provider]["name"], _headers(provider, key)

    def get(path, **params):
        try:
            r = requests.get(url + path, params=params, headers=head, timeout=20,
                             allow_redirects=False)
        except requests.RequestException:
            raise ModelError(f"Could not reach {name}") from None
        bad_key = r.status_code in (401, 403) or (
            r.status_code == 400 and "api key" in r.text.lower())
        if bad_key:
            raise ModelError(f"{name} rejected this key")
        return r

    if provider == "openrouter":  # its model list is public, so check the key itself
        r = get("/key")
        if not r.ok:
            raise ModelError(_problem(provider, r, key))
    r = get("/models", **({"limit": 1000} if provider == "anthropic" else {}))
    if provider == "custom" and r.status_code in (404, 405, 501):
        return []  # some services have no list: the model ID is typed by hand
    try:
        if not r.ok:
            raise ModelError(_problem(provider, r, key))
        found = r.json()["data"]
        found = found if isinstance(found, list) else []
    except (ValueError, KeyError, TypeError):
        raise ModelError(f"{name} did not answer like an AI service. Check the address") from None

    out = []
    for m in found:
        mid = str(m.get("id", "")).removeprefix("models/")
        if not mid or re.search(
                r"embed|whisper|tts|dall-e|moderation|transcribe|realtime|audio|sora|imagen|veo|"
                r"lyria|aqa|davinci|babbage|instruct-0914|(^|[-/])image", mid, re.I):
            continue
        if provider == "openai" and not re.match(r"(gpt|o\d|chatgpt|ft:)", mid):
            continue
        vision = None  # unknown
        if provider == "anthropic":
            vision = True
        elif provider == "openrouter":
            arch = m.get("architecture") or {}
            vision = "image" in (arch.get("input_modalities") or [])
            if "text" not in (arch.get("output_modalities") or ["text"]):
                continue
        out.append({"id": mid, "label": m.get("display_name") or mid, "vision": vision,
                    "created": m.get("created") or 0})
    if provider == "openai":
        out.sort(key=lambda m: -m["created"])
    elif provider != "anthropic":  # Claude's list is already newest first
        out.sort(key=lambda m: m["label"].lower())
    return out


def _mime(data):
    if data[:4] == b"\x89PNG":
        return "image/png"
    return "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"


def chat(provider, model, prompt, images=()):
    if provider not in PROVIDERS:
        raise ModelError(f"Unknown AI service: {provider}")
    name, key, url = PROVIDERS[provider]["name"], get_key(provider), get_url(provider)
    if not connected(provider):
        raise ModelError(f"{name} is not connected. Add its key in Settings")
    content = []
    anthropic = PROVIDERS[provider]["kind"] == "anthropic"
    for data in images:
        b64 = base64.b64encode(data).decode()
        content.append(
            {"type": "image", "source": {"type": "base64", "media_type": _mime(data), "data": b64}}
            if anthropic else
            {"type": "image_url", "image_url": {"url": f"data:{_mime(data)};base64,{b64}"}})
    content.append({"type": "text", "text": prompt})
    # No temperature: several current models refuse it
    body = {"model": model, "messages": [{"role": "user", "content": content if images else prompt}]}
    if anthropic:
        body["max_tokens"] = 16000  # includes any thinking
    path = "/messages" if anthropic else "/chat/completions"

    for attempt in range(4):
        wait = 3 * 2 ** attempt
        try:
            r = requests.post(url + path, json=body, headers=_headers(provider, key),
                              timeout=300, allow_redirects=False)
        except requests.RequestException:
            problem = f"Could not reach {name}. Check your internet connection"
        else:
            if r.ok and r.status_code < 300:
                return _text(r, anthropic, name)
            problem = _problem(provider, r, key)
            no_credit = re.search(r"insufficient_quota|billing|credit balance", r.text, re.I)
            if r.status_code < 500 and (r.status_code not in (408, 409, 429) or no_credit):
                raise ModelError(problem)
            try:
                wait = min(60.0, max(wait, float(r.headers.get("retry-after", 0))))
            except ValueError:
                pass
        if attempt < 3:
            time.sleep(wait)
    raise ModelError(problem)


def _text(r, anthropic, name):
    try:
        d = r.json()
        if anthropic:
            text = "".join(b["text"] for b in d["content"] if b["type"] == "text")
            why = d.get("stop_reason")
        else:
            choice = d["choices"][0]
            text, why = choice["message"].get("content") or "", choice.get("finish_reason")
            if isinstance(text, list):
                text = "".join(p.get("text", "") for p in text)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise ModelError(f"{name} sent an answer this app cannot read") from None
    if not text.strip():
        raise RuntimeError(f"{name} sent an empty answer ({why})")
    return text.strip()
