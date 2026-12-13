#!/usr/bin/env bash
# One-time setup: Python backend env, Expo app packages, checks. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null || { echo "missing: $1 ($2)"; exit 1; }; }
need uv "https://docs.astral.sh/uv/"
need node "https://nodejs.org (v20+)"
need ffmpeg "static macOS build: https://ffmpeg.martin-riedl.de, copy ffmpeg + ffprobe into ~/.local/bin"
need ffprobe "ships with ffmpeg"

echo "== backend"
[ -d .venv ] || uv venv --python 3.12
uv pip install -q -r pyproject.toml
[ -f .env ] || { cp .env.example .env; echo "created .env: add REACTOR_API_KEY and OPENAI_API_KEY"; }

echo "== mobile (Expo Go)"
cd mobile
npm install --no-fund --no-audit
npx expo install --check
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
[ -f .env ] || echo "EXPO_PUBLIC_API_URL=http://${IP}:8000" > .env
npx --yes expo-doctor
echo "done. Start everything with scripts/dev.sh"
