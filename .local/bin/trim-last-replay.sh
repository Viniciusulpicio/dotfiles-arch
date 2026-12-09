#!/usr/bin/env bash
set -euo pipefail

replays_dir="$HOME/Vídeos/Replays"
latest="$(find "$replays_dir" -maxdepth 1 -type f \( -name '*.mp4' -o -name '*.mkv' \) -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -n 1 | cut -d' ' -f2- || true)"

if [ -n "$latest" ] && [ -f "$latest" ]; then
  exec "$HOME/.local/bin/edit-video.sh" "$latest"
else
  notify-send -a "Replay Buffer" -i dialog-information -t 3000 \
    "Nenhum replay encontrado" "Aperte Alt+Z para salvar os últimos 3 minutos."
fi
