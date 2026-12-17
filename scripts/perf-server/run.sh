#!/usr/bin/env bash
set -eu
here=$(cd -- "$(dirname -- "$0")" && pwd)
if command -v python3 >/dev/null; then exec python3 "$here/profile.py" "$@"; fi
exec python "$here/profile.py" "$@"
