#!/usr/bin/env bash
set -euo pipefail

SERVICE="gpu-screen-recorder-replay.service"

if systemctl --user is-active --quiet "$SERVICE"; then
  systemctl --user kill -s SIGUSR1 --kill-who=main "$SERVICE"
else
  notify-send -u normal -a "Replay Buffer" -i dialog-information -t 3000 \
    "Replay inativo" "Reiniciando serviço de gravação..."
  systemctl --user start "$SERVICE"
fi
