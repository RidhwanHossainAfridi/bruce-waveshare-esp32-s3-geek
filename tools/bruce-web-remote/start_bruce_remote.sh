#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
URL="http://127.0.0.1:8765"
echo "Starting Bruce Local Web Remote on $URL ..."
(sleep 1.5 && (open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null || true)) &
exec python3 "$DIR/server.py" --host 127.0.0.1 --port 8765 --serial auto "$@"
