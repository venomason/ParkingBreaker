#!/usr/bin/env bash
# One-time setup and verification for the separate MiniMax pay-as-you-go Flash key.
#   scripts/flash-key.sh set      hidden prompt; stores in OS keychain or gitignored .env.flash.local
#   scripts/flash-key.sh verify   one minimal Flash call; prints only OK or FAILED with a status
#   scripts/flash-key.sh run CMD  runs CMD with MINIMAX_FLASH_API_KEY loaded (not printed)
set -euo pipefail
umask 077
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -x "$root/backend/.venv/bin/python" ]]; then
  py=("$root/backend/.venv/bin/python")
else
  py=(uv run --quiet --project "$root/backend" --no-sync python)
fi
export PYTHONPATH="$root/backend/src${PYTHONPATH:+:$PYTHONPATH}"
action="${1:-}"
case "$action" in
  set|verify)
    exec "${py[@]}" -m parkingbreaker.flash_key "$action"
    ;;
  run)
    shift
    if [[ $# -eq 0 ]]; then
      echo "usage: scripts/flash-key.sh run COMMAND [ARGS...]" >&2
      exit 2
    fi
    if [[ -z "${MINIMAX_FLASH_API_KEY:-}" ]]; then
      MINIMAX_FLASH_API_KEY="$("${py[@]}" -c 'from parkingbreaker.flash_key import stored_flash_key; import sys; sys.stdout.write(stored_flash_key())')"
      export MINIMAX_FLASH_API_KEY
    fi
    if [[ -z "$MINIMAX_FLASH_API_KEY" ]]; then
      echo "MINIMAX_FLASH_API_KEY is not stored; run scripts/flash-key.sh set" >&2
      exit 1
    fi
    export PB_USE_FLASH_KEY=1
    exec "$@"
    ;;
  *)
    echo "usage: scripts/flash-key.sh set|verify|run COMMAND [ARGS...]" >&2
    exit 2
    ;;
esac
