#!/usr/bin/env bash
set -euo pipefail

export GDK_DISABLE="${GDK_DISABLE:+${GDK_DISABLE},}dmabuf"
exec video-trimmer "$@"
