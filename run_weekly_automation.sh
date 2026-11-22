#!/bin/bash
# Master Sunday runner:
# 1. Scans WTTJ & LinkedIn for new AI / Agentic / LLM / Data / Python internships & alternances
# 2. Generates tailored zero-placeholder French cover letters
# 3. Runs Unified ATS Orchestrator (single persistent browser tab, DOM pre-inspection, WTTJ native + LinkedIn SDUI Easy Apply + External ATS handlers)
# 4. Commits & pushes applications.db to Git
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
mkdir -p "$DIR/reports"
LOG_FILE="$DIR/reports/sunday_automation_$(date +%Y-%m-%d).log"

echo "=== Starting Weekly Sunday Job Hunter & Unified ATS Orchestrator: $(date) ===" | tee -a "$LOG_FILE"

cd "$DIR"

# Paso 0: Pre-flight de sesiones activas (WTTJ, LinkedIn, Indeed y ATS autenticados)
# Si falta alguna sesión obligatoria, abre el navegador y espera al login antes de continuar.
echo "🔐 [0/2] Verificando sesiones activas antes de lanzar la automatización..." | tee -a "$LOG_FILE"
"$VENV_PYTHON" "$DIR/session_guard.py" --timeout 600 2>&1 | tee -a "$LOG_FILE"

# Paso 1: Descubrimiento de nuevas ofertas y generación de cartas de motivación
"$VENV_PYTHON" -c "
import asyncio
from job_applier import run_pipeline_async
print('🔍 [1/2] Escaneando nuevas ofertas en WTTJ y LinkedIn y generando cartas de motivación...')
asyncio.run(run_pipeline_async())
" 2>&1 | tee -a "$LOG_FILE"

# Paso 2: Postulación automática en 1 sola ventana con pre-inspección DOM (WTTJ + LinkedIn Easy Apply + ATS Externos)
"$VENV_PYTHON" "$DIR/unified_ats_orchestrator.py" 2>&1 | tee -a "$LOG_FILE"

# Paso 3: Sincronizar base de datos con Git
git add applications.db ats_handlers/ 2>/dev/null || true
git commit -m "chore(weekly-run): automated Sunday job applications update ($(date +%Y-%m-%d))" 2>/dev/null || true
git push origin main 2>/dev/null || true

echo "=== Weekly Job Hunter Completed: $(date) ===" | tee -a "$LOG_FILE"
