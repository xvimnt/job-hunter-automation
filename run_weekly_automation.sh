#!/bin/bash
# Master Sunday runner: Scans -> Generates Cover Letters -> Auto-Applies -> Logs
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
LOG_FILE="$DIR/reports/sunday_automation_$(date +%Y-%m-%d).log"

echo "=== Starting Weekly Sunday Job Hunter & Auto-Applier: $(date) ===" | tee -a "$LOG_FILE"

cd "$DIR"
"$VENV_PYTHON" "$DIR/auto_batch_applier.py" 2>&1 | tee -a "$LOG_FILE"

echo "=== Weekly Job Hunter Completed: $(date) ===" | tee -a "$LOG_FILE"
