#!/bin/bash
# LawLab — arranque local. Delega en scripts/arrancar.sh (backend + web).
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/scripts/arrancar.sh" "$@"
