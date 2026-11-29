#!/bin/bash
# Prepares the project. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

missing=()
for tool in uv npm ffmpeg curl; do command -v "$tool" >/dev/null || missing+=("$tool"); done
if [ ${#missing[@]} -gt 0 ]; then
  echo "Please install first: ${missing[*]}"
  echo "With Homebrew: brew install uv node ffmpeg"
  exit 1
fi

echo "1/4 Python packages"
uv sync --frozen --quiet

echo "2/4 Interface"
(cd ui && npm ci --silent && npm run --silent build)

echo "3/4 Voice model (about 350 MB)"
mkdir -p models
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
fetch() { # file, sha256
  if [ -f "models/$1" ] && echo "$2  models/$1" | shasum -a 256 -c --status; then return; fi
  curl -fL --progress-bar -o "models/$1.part" "$base/$1"
  if ! echo "$2  models/$1.part" | shasum -a 256 -c --status; then
    rm -f "models/$1.part"
    echo "The download of $1 is damaged or has changed. Nothing was installed."
    exit 1
  fi
  mv "models/$1.part" "models/$1"
}
fetch kokoro-v1.0.onnx 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
fetch voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d

echo "4/4 Settings file"
if [ ! -f .env ]; then (umask 077 && cp .env.example .env); fi
chmod 600 .env

echo
echo "Ready. Start the app with:  uv run python server.py"
echo "For local AI, also install Ollama and run:  ollama pull qwen3.5:9b-mlx"
