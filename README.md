# Text to Video

Type a topic and get a narrated video. AI writes the script, picks matching photos and the voice
speaks it. Runs with local models through [Ollama](https://ollama.com), or with Claude, OpenAI,
Gemini, OpenRouter and any OpenAI-compatible service.

![The New Video screen](docs/new-video.png)

![A finished video with its editable scenes](docs/project.png)

## Features

- **Reel and wide** videos from one topic: 1080x1920 and 1920x1080
- **Local or online AI**, mixed freely: for example Claude for the script and a local model for photos
- **Natural voices** that run offline, in English and Hindi
- **Photos from Unsplash**, chosen by a model that looks at them, with credits saved for each video
- **Captions**, camera movement and crossfades
- **Editable**: change any scene and rebuild. Only the changed scenes get new photos and audio
- **A macOS-style interface** with light and dark modes, and a command line

## How it works

| Step | What happens | Tool |
|---|---|---|
| 1. Script | Writes the narration and a photo search for each scene | Ollama or an online model |
| 2. Photos | Searches Unsplash and chooses the best photo | A vision model, local or online |
| 3. Voice | Speaks each scene | [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), always local |
| 4. Render | Adds movement, captions and sound | ffmpeg |

## Requirements

- macOS. It is developed on Apple Silicon; captions use macOS fonts, so other systems do not work yet
- [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) and ffmpeg: `brew install uv node ffmpeg`
- A free [Unsplash Access Key](https://unsplash.com/developers)
- [Ollama](https://ollama.com) with about 9 GB of free disk space, **or** an API key for an online service

## Install

```bash
git clone https://github.com/thisisvikasmourya/text-to-video.git
cd text-to-video
./setup.sh
ollama pull qwen3.5:9b-mlx   # only for local AI
uv run python server.py
```

Open http://localhost:8787, go to **Settings**, and add your Unsplash key. To use online AI, connect
a service there, choose its model and press **Test**.

## Command line

```bash
uv run python make_video.py "Why honeybees matter"
```

Videos are saved in `output/`, with the script, photos, audio and `credits.txt`.

| Option | Meaning |
|---|---|
| `--format reel`, `wide` or `both` | which video to make |
| `--seconds 45` | approximate length |
| `--lang en` or `hi` | English or Hindi |
| `--voice am_michael` | another Kokoro voice, such as `af_heart`, `bm_george` or `hm_omega` |
| `--speed 1.1` | speaking speed |
| `--model`, `--photo-model` | an Ollama model, or `provider::model` such as `anthropic::MODEL` |
| `--no-captions` | no text on the video |
| `--script-only` | only write the script, so you can edit it |
| `--resume output/FOLDER` | continue after editing `script.json` or after an error |

## Privacy and cost

With Ollama, only the photo search and download use the internet. An online model receives your
topic, script and photo previews, and the service may charge you. Keys are kept in `.env` on your
computer. See [SECURITY.md](SECURITY.md).

## Limits

- Unsplash demo keys allow 50 requests an hour. A scene uses about 2 per format, so a 45 second
  video in both formats uses about 24
- Photos are still images with camera movement
- AI makes mistakes: check the script and photos before you publish a video
- If local models fail with `mlx runner exited unexpectedly`, restart Ollama

## Project layout

| Path | Contents |
|---|---|
| `make_video.py` | command line |
| `server.py` | local server for the interface |
| `text_to_video/` | script, photos, voice, rendering and AI services |
| `ui/` | React and Vite interface |
| `tests/` | tests, run with `uv run pytest` |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The code in this repository is released under the [MIT License](LICENSE).

It uses other projects that have their own licenses and are downloaded separately. In particular,
`kokoro-onnx` depends on `phonemizer` and eSpeak NG, which are GPL-3.0 or later. If you distribute
a packaged app that includes them, their terms apply to it. The Kokoro voice model is Apache-2.0.

Photos come from Unsplash under the [Unsplash License](https://unsplash.com/license), and your use
of its API must follow the [API guidelines](https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines).
Please credit the photographers listed in `credits.txt`.

Not affiliated with or endorsed by Apple, Ollama, Unsplash, Anthropic, OpenAI, Google or OpenRouter.
macOS is a trademark of Apple Inc.
