import base64
import re

import requests

from . import providers
from .config import GAP, LANGS, MODEL, OLLAMA_URL
from .providers import ModelError


def chat(prompt, images=(), model=MODEL, temperature=0.7, schema=None):
    """Ask a local or online model, and return its text."""
    provider, name = providers.split(model)
    if provider != "ollama":
        return providers.chat(provider, name, prompt, images)
    message = {"role": "user", "content": prompt}
    if images:
        message["images"] = [base64.b64encode(i).decode() for i in images]
    body = {"model": model, "messages": [message], "stream": False, "think": False,
            "options": {"temperature": temperature, "num_ctx": 8192}}
    if schema:
        body["format"] = schema
    try:
        r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=600, json=body)
    except requests.ConnectionError:
        raise ModelError("Ollama is not running. Start it and try again") from None
    if not r.ok:
        raise RuntimeError(f"Ollama could not run {model}: {r.text[:200]} "
                           "(try restarting Ollama)")
    return r.json()["message"]["content"].strip()


def unload(model=MODEL):
    """Free the model's memory before voice and rendering."""
    if providers.split(model)[0] != "ollama":
        return
    try:
        requests.post(f"{OLLAMA_URL}/api/generate", timeout=60,
                      json={"model": model, "keep_alive": 0})
    except requests.RequestException:
        pass  # only an optimisation


def write_script(topic, seconds, lang, model=MODEL):
    language, _, _, wps = LANGS[lang]
    n = max(3, min(10, round(seconds / 7)))
    words = max(8, round((seconds / n - GAP) * wps))
    total = words * n
    prompt = f"""Write the voiceover for a short video about: {topic}

Language of narration: {language}
Exactly {n} scenes. Each narration is 2 sentences with {words + 2} to {words + 6} words in total.
The whole script must have about {total} words.
Rules:
- Scene 1 opens with a strong hook. The last scene ends with a memorable closing line.
- Plain spoken sentences only: no emojis, hashtags, markdown or stage directions.
- Only state facts you are confident about. Avoid exact numbers unless well known.
- image_query: 2 to 4 ENGLISH words naming a concrete thing that a stock photo
  would show for that scene. Make every scene's query different.
- title: short, in the narration language.

Reply in exactly this form, with nothing else:
TITLE: the title
SCENE: the narration
IMAGE: the image query
SCENE: the next narration
IMAGE: the next image query"""
    best, note = None, ""
    for _ in range(4):  # small models often write too little, so check and ask again
        title, scenes = _parse(chat(prompt + note, model=model))
        scenes = scenes[:n]
        got = sum(len(s["narration"].split()) for s in scenes)
        if len(scenes) >= 2 and (best is None or abs(got - total) < abs(best[0] - total)):
            best = (got, title or topic, scenes)
        if best and abs(best[0] - total) <= total * 0.15:
            break
        note = (f"\n\nYour last try had {len(scenes)} scenes and {got} words of narration. "
                f"Write {n} scenes and about {total} words, so {words} in every scene.")
    if best is None:
        raise RuntimeError(f"{model} did not return a usable script, please run it again")
    return {"title": best[1], "topic": topic, "lang": lang, "scenes": best[2]}


def _parse(text):
    title, scenes, narration = "", [], None
    for line in text.splitlines():
        m = re.match(r"[\s*#]*(TITLE|SCENE|IMAGE)[\s\d*]*:[\s*]*(.+)", line, re.I)
        if not m:
            continue
        kind, value = m[1].upper(), m[2].strip().strip('*"').strip()
        if kind == "TITLE":
            title = value
        elif kind == "SCENE":
            narration = value
        elif narration and value:
            scenes.append({"narration": narration, "image_query": value})
            narration = None
    return title, scenes


def choose_photo(narration, query, thumbs, model=MODEL):
    """Return the index of the best thumbnail."""
    prompt = f"""You are given {len(thumbs)} photos, numbered 1 to {len(thumbs)} in order.
Choose the best one for this video scene.
Narration: {narration}
Looking for: {query}
Prefer a relevant, clear, attractive photo without text or watermarks.
Reply with JSON only: {{"choice": <number>, "reason": "<short reason>"}}"""
    schema = {"type": "object", "required": ["choice"],
              "properties": {"choice": {"type": "integer"}, "reason": {"type": "string"}}}
    text = chat(prompt, images=thumbs, model=model, temperature=0, schema=schema)
    # Read the fields directly: the reply is not always perfectly valid JSON
    m = re.search(r'"choice"\D{0,5}(\d+)', text)
    if not m or not 1 <= int(m[1]) <= len(thumbs):
        return 0, "unclear answer, using the first result"
    reason = re.search(r'"reason"\s*:\s*"(.*?)"', text)
    return int(m[1]) - 1, reason[1] if reason else ""
