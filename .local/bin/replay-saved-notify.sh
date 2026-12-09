#!/usr/bin/env bash
set -euo pipefail

filepath="${1:-}"
clip_name="$(basename "${filepath:-replay.mp4}")"

(
  action="$(timeout 120 notify-send \
    -a "Replay Buffer" \
    -i video-x-generic \
    -t 8000 \
    -A "trim=Cortar clipe" \
    -A "open=Abrir pasta" \
    "Replay salvo" "${clip_name} em ~/Vídeos/Replays" 2>/dev/null || true)"

  case "$action" in
    trim)
      if [ -n "$filepath" ] && [ -f "$filepath" ]; then
        setsid -f "$HOME/.local/bin/edit-video.sh" "$filepath" >/dev/null 2>&1
      fi
      ;;
    open)
      if [ -n "$filepath" ] && [ -f "$filepath" ]; then
        setsid -f nautilus --select "$filepath" >/dev/null 2>&1
      else
        setsid -f nautilus "$HOME/Vídeos/Replays" >/dev/null 2>&1
      fi
      ;;
  esac
) >/dev/null 2>&1 </dev/null &
