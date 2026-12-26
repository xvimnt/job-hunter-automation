#!/bin/bash
# Unified 3-track launcher: ./run_track.sh [cdi | stage | student]
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
TRACK="${1:-cdi}"
cd "$DIR"

case "$TRACK" in
  cdi)
    export JOB_TRACK="cdi"
    export JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_2027.pdf"
    export JOB_HUNTER_DB_PATH="$DIR/applications.db"
    export ENGLISH_ONLY="${ENGLISH_ONLY:-1}"
    exec bash "$DIR/run_weekly_automation.sh"
    ;;
  stage)
    export JOB_TRACK="stage"
    export JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Stage.pdf"
    export JOB_HUNTER_DB_PATH="$DIR/stage_applications.db"
    export ENGLISH_ONLY="${ENGLISH_ONLY:-0}"
    export INCLUDE_STAGES="1"
    echo "🎓 [TRACK: STAGE / ALTERNANCE] CV=$JOB_HUNTER_CV_PATH | DB=$JOB_HUNTER_DB_PATH"
    exec bash "$DIR/run_weekly_automation.sh"
    ;;
  student)
    export JOB_TRACK="student"
    export JOB_HUNTER_CV_PATH="$DIR/Javier_Monterroso_CV_Student_FR.pdf"
    export JOB_HUNTER_DB_PATH="$DIR/student_applications.db"
    echo "🧑‍🎓 [TRACK: JOB ÉTUDIANT] CV=$JOB_HUNTER_CV_PATH | DB=$JOB_HUNTER_DB_PATH"
    exec bash "$DIR/run_student_automation.sh"
    ;;
  *)
    echo "Usage: $0 [cdi | stage | student]"
    exit 1
    ;;
esac
