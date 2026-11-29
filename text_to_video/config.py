import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

UNSPLASH_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:9b-mlx")  # writes the script
PHOTO_MODEL = os.getenv("OLLAMA_PHOTO_MODEL", "qwen3.5:9b-mlx")  # must support vision
KOKORO_MODEL = ROOT / "models" / "kokoro-v1.0.onnx"
KOKORO_VOICES = ROOT / "models" / "voices-v1.0.bin"

FPS = 30
CROSSFADE = 0.5  # seconds
GAP = 0.6        # silence after each scene; must be >= CROSSFADE
FORMATS = {
    "reel": (1080, 1920, "portrait"),
    "wide": (1920, 1080, "landscape"),
}
LANGS = {  # name in prompt, espeak language, default voice, words per second
    "en": ("English", "en-us", "af_heart", 2.5),
    "hi": ("Hindi (Devanagari script)", "hi", "hf_alpha", 2.5),
}
