import hashlib

import soundfile as sf

from .config import KOKORO_MODEL, KOKORO_VOICES, LANGS


def make_voice(script, voice, speed, folder, log):
    """One WAV per scene. Returns [(path, seconds)]."""
    folder.mkdir(parents=True, exist_ok=True)
    kokoro, out = None, []
    espeak_lang = LANGS[script["lang"]][1]
    if voice.startswith("b"):
        espeak_lang = "en-gb"
    for n, scene in enumerate(script["scenes"], 1):
        key = f"{voice}|{speed}|{scene['narration']}"
        tag = hashlib.sha1(key.encode()).hexdigest()[:8]
        path = folder / f"{n:02d}-{tag}.wav"
        if not path.exists():
            if kokoro is None:
                from kokoro_onnx import Kokoro
                kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
                if voice not in kokoro.get_voices():
                    raise RuntimeError(f"Unknown voice '{voice}'. Options: "
                                       + ", ".join(kokoro.get_voices()))
            samples, rate = kokoro.create(
                scene["narration"], voice=voice, speed=speed, lang=espeak_lang)
            sf.write(path, samples, rate)
            log(f"  voice {n}: {len(samples) / rate:.1f}s")
        out.append((path, sf.info(path).duration))
    return out
