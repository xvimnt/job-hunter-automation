#!/bin/bash
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
cd "$DIR"
exec "$VENV_PYTHON" "$DIR/desktop_runner/runner_app.py"
