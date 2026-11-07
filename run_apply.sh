#!/bin/bash
# Wrapper to run auto_apply with the uv-managed venv containing Playwright
DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"

if [ -f "$VENV_PYTHON" ]; then
    exec "$VENV_PYTHON" "$DIR/auto_apply.py" "$@"
else
    exec python3 "$DIR/auto_apply.py" "$@"
fi
