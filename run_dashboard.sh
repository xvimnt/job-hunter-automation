#!/bin/bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
cd "$DIR"
echo "Starting Job Hunter Dashboard on http://127.0.0.1:8765"
exec "$VENV_PYTHON" -m uvicorn web_dashboard.app:app --host 127.0.0.1 --port 8765 --reload
