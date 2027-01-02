#!/bin/bash
# Master 3-Track Runner (CDI + Stage/Alternance IA + Job Étudiant):
# 0. Pre-flight headless session verification (once across all tracks)
# 1. Track CDI     -> applications.db         + Javier_Monterroso_CV_2027.pdf       + cover_letters/
# 2. Track STAGE   -> stage_applications.db   + Javier_Monterroso_CV_Stage.pdf      + cover_letters_stage/
# 3. Track STUDENT -> student_applications.db + Javier_Monterroso_CV_Student_FR.pdf + cover_letters_student/
# 4. Safely merges origin/main applications.db discoveries, commits & pushes via sync_db_and_push.py
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python"
mkdir -p "$DIR/reports"
LOG_FILE="$DIR/reports/daily_automation_$(date +%Y-%m-%d).log"

echo "=== Starting 3-Track Job Hunter (CDI + Stage + Student): $(date) ===" | tee -a "$LOG_FILE"
cd "$DIR"

# Paso 0: Pre-flight de sesiones activas (WTTJ, LinkedIn, Indeed y ATS autenticados)
echo "🔐 [0/4] Verificando sesiones activas antes de lanzar los 3 tracks..." | tee -a "$LOG_FILE"
"$VENV_PYTHON" "$DIR/session_guard.py" --timeout 600 2>&1 | tee -a "$LOG_FILE"

export LOOKBACK_HOURS="${LOOKBACK_HOURS:-168}"

# Paso 1: Track CDI (Full-Time Full-Stack & AI)
if [ "${SKIP_CDI:-0}" != "1" ]; then
  echo "💼 [1/4] Track CDI -> applications.db | CV=Javier_Monterroso_CV_2027.pdf" | tee -a "$LOG_FILE"
  JOB_TRACK="cdi" \
  INCLUDE_STAGES="0" \
  ENGLISH_ONLY="${ENGLISH_ONLY:-1}" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_2027.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/applications.db" \
  JOB_HUNTER_LETTERS_DIR="$DIR/cover_letters" \
  "$VENV_PYTHON" -c "
import asyncio
from job_applier import run_pipeline_async
asyncio.run(run_pipeline_async())
" 2>&1 | tee -a "$LOG_FILE"

  JOB_TRACK="cdi" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_2027.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/applications.db" \
  "$VENV_PYTHON" "$DIR/unified_ats_orchestrator.py" 2>&1 | tee -a "$LOG_FILE"
fi

# Paso 2: Track STAGE / ALTERNANCE IA (ECE Paris, Bac+3 -> Master IA)
if [ "${SKIP_STAGE:-0}" != "1" ]; then
  echo "🎓 [2/4] Track STAGE/ALTERNANCE -> stage_applications.db | CV=Javier_Monterroso_CV_Stage.pdf" | tee -a "$LOG_FILE"
  mkdir -p "$DIR/cover_letters_stage"
  JOB_TRACK="stage" \
  INCLUDE_STAGES="1" \
  ENGLISH_ONLY="0" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Stage.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/stage_applications.db" \
  JOB_HUNTER_LETTERS_DIR="$DIR/cover_letters_stage" \
  "$VENV_PYTHON" -c "
import asyncio
from job_applier import run_pipeline_async
asyncio.run(run_pipeline_async())
" 2>&1 | tee -a "$LOG_FILE"

  JOB_TRACK="stage" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Stage.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/stage_applications.db" \
  "$VENV_PYTHON" "$DIR/unified_ats_orchestrator.py" 2>&1 | tee -a "$LOG_FILE"
fi

# Paso 3: Track JOB ÉTUDIANT (Temps partiel, sáb-dom-lun)
if [ "${SKIP_STUDENT:-0}" != "1" ]; then
  echo "🧑‍🎓 [3/4] Track JOB ÉTUDIANT -> student_applications.db | CV=Javier_Monterroso_CV_Student_FR.pdf" | tee -a "$LOG_FILE"
  JOB_TRACK="student" \
  JOB_HUNTER_MODE="student" \
  JOB_HUNTER_PROFILE_PATH="$DIR/student_profile.json" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Student_FR.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/student_applications.db" \
  "$VENV_PYTHON" "$DIR/student_applier.py" 2>&1 | tee -a "$LOG_FILE"

  JOB_TRACK="student" \
  JOB_HUNTER_MODE="student" \
  JOB_HUNTER_PROFILE_PATH="$DIR/student_profile.json" \
  JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Student_FR.pdf" \
  JOB_HUNTER_DB_PATH="$DIR/student_applications.db" \
  "$VENV_PYTHON" "$DIR/student_orchestrator.py" 2>&1 | tee -a "$LOG_FILE"
fi

# Paso 3.5: Auditoría de falsos positivos en external_ats_review (para detectar formularios abiertos y ofertas cerradas)
if [ "${SKIP_AUDIT:-0}" != "1" ]; then
  echo "🔎 [3.5/4] Auditando external_ats_review para detectar falsos positivos y ofertas cerradas..." | tee -a "$LOG_FILE"
  JOB_HUNTER_DB_PATH="$DIR/applications.db" \
  AUDIT_LIMIT="${AUDIT_LIMIT:-30}" \
  "$VENV_PYTHON" "$DIR/audit_external_ats_reviews.py" --db "$DIR/applications.db" --limit "${AUDIT_LIMIT:-30}" 2>&1 | tee -a "$LOG_FILE"
fi

# Paso 4: Merge seguro con origin/main y push a Git
echo "🔄 [4/4] Sincronizando con origin/main..." | tee -a "$LOG_FILE"
"$VENV_PYTHON" "$DIR/sync_db_and_push.py" 2>&1 | tee -a "$LOG_FILE"

# Paso 4.5: Sincronizar las 3 BDs (CDI, Stage, Student) con Supabase (Cold Reach CRM dashboard)
if [ -f "$DIR/sync_to_supabase.py" ]; then
  echo "☁️ [4.5/4] Sincronizando aplicaciones con Supabase (Cold Reach CRM)..." | tee -a "$LOG_FILE"
  "$VENV_PYTHON" "$DIR/sync_to_supabase.py" 2>&1 | tee -a "$LOG_FILE" || echo "⚠️ Supabase sync omitido (revisa .env o conexión)." | tee -a "$LOG_FILE"
fi

echo "=== 3-Track Job Hunter Completed: $(date) ===" | tee -a "$LOG_FILE"
