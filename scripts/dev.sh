#!/usr/bin/env bash
# Start the backend (port 8000) and the Expo dev server for Expo Go (port 8082, LAN).
set -euo pipefail
cd "$(dirname "$0")/.."
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
echo "EXPO_PUBLIC_API_URL=http://${IP}:8000" > mobile/.env

if ! curl -s -m 2 localhost:8000/health >/dev/null; then
  .venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port 8000 > data/server.log 2>&1 &
  echo "backend: http://${IP}:8000  (web page too; log: data/server.log)"
else
  echo "backend already running on :8000"
fi
# Expo Go refuses a project when the phone is signed in to Expo and the CLI is not: sign the CLI in.
if [ -z "${EXPO_TOKEN:-}" ] && grep -q '^EXPO_TOKEN=' .env 2>/dev/null; then
  export EXPO_TOKEN="$(grep '^EXPO_TOKEN=' .env | cut -d= -f2-)"
fi
cd mobile
npx expo whoami >/dev/null 2>&1 || echo "note: Expo CLI is not signed in. If Expo Go on the phone is signed in, run 'npx expo login' or set EXPO_TOKEN in .env"
echo "Expo Go: scan the QR code below with the iPhone camera (same Wi-Fi as this Mac)"
npx expo start --lan --port "${EXPO_PORT:-8082}"
