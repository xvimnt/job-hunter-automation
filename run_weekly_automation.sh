#!/bin/bash
# Master daily runner:
# 0. Pre-flight headless session verification (non-Workday portals; Workday auto-auths via .env)
# 1. Scans WTTJ, LinkedIn, Indeed & HelloWork for English-speaking CDI Full-Stack + AI jobs (no stages/alternances)
# 2. Generates tailored zero-placeholder EN cover letters (Javier_Monterroso_CV_2027.pdf)
# 3. Runs Unified ATS Orchestrator invisibly in headless mode (HEADLESS=1 default, 1 persistent browser tab, Phase 2 retries)
# 4. Safely merges origin/main applications.db discoveries, commits & pushes via sync_db_and_push.py
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
mkdir -p "$DIR/reports"
LOG_FILE="$DIR/reports/daily_automation_$(date +%Y-%m-%d).log"

echo "=== Starting Daily CDI Full-Stack & AI Job Hunter & Unified ATS Orchestrator: $(date) ===" | tee -a "$LOG_FILE"

cd "$DIR"

# Paso 0: Pre-flight de sesiones activas (WTTJ, LinkedIn, Indeed y ATS autenticados)
# Si falta alguna sesión obligatoria, abre el navegador y espera al login antes de continuar.
echo "🔐 [0/2] Verificando sesiones activas antes de lanzar la automatización..." | tee -a "$LOG_FILE"
"$VENV_PYTHON" "$DIR/session_guard.py" --timeout 600 2>&1 | tee -a "$LOG_FILE"

# Paso 1: Descubrimiento de nuevas ofertas CDI en inglés (sin stages) y generación de cartas de motivación
export ENGLISH_ONLY="${ENGLISH_ONLY:-1}"
export LOOKBACK_HOURS="${LOOKBACK_HOURS:-168}"
"$VENV_PYTHON" -c "
import asyncio
from job_applier import run_pipeline_async
print(f'🔍 [1/2] Escaneando ofertas CDI en inglés (últimas {__import__(\"os\").environ.get(\"LOOKBACK_HOURS\", \"168\")}h, sin stages) en WTTJ, LinkedIn, Indeed y HelloWork y generando cartas...')
asyncio.run(run_pipeline_async())
" 2>&1 | tee -a "$LOG_FILE"

# Paso 2: Postulación automática en 1 sola ventana con pre-inspección DOM (WTTJ + LinkedIn Easy Apply + ATS Externos)
"$VENV_PYTHON" "$DIR/unified_ats_orchestrator.py" 2>&1 | tee -a "$LOG_FILE"

# Paso 3: Merge seguro con origin/main y push a Git (conservando applied/closed locales sin perder ofertas nuevas de CI)
"$VENV_PYTHON" "$DIR/sync_db_and_push.py" 2>&1 | tee -a "$LOG_FILE"

echo "=== Daily CDI Job Hunter Completed: $(date) ===" | tee -a "$LOG_FILE"
