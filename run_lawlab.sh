#!/bin/bash
# LawLab — arranque local. Delega en scripts/alfa.sh (backend + web).
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/scripts/alfa.sh" "$@"
