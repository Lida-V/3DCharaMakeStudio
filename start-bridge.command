#!/bin/sh
# Finder starts Terminal outside the app. Use the same default workspace as the HTML.
set -eu
cd -P "$(dirname "$0")"
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export PYTHONUTF8=1
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
    printf '%s\n' 'Python 3.9 以上をインストールしてください。' \
        'Install Python 3.9 or newer from https://www.python.org/downloads/macos/' >&2
    exit 1
fi
exec python3 "$PWD/bridge/chara_bridge.py" serve --open "$@"
