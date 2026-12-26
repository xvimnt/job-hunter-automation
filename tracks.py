#!/usr/bin/env python3
"""
Unified 3-track job search & CV architecture for Javier Monterroso.
Tracks:
  - cdi:     Full-time CDI Full-Stack & AI Engineer (applications.db, Javier_Monterroso_CV_2027.pdf)
  - stage:   6-month Stage / Master's Alternance IA (stage_applications.db, Javier_Monterroso_CV_Stage.pdf)
  - student: Job Étudiant / Temps Partiel (student_applications.db, Javier_Monterroso_CV_Student_FR.pdf)
"""

from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent

TRACKS: Dict[str, Dict[str, Any]] = {
    "cdi": {
        "key": "cdi",
        "label": "CDI — Full-Stack & AI",
        "short_label": "CDI",
        "description": "Puestos Full-Time CDI en inglés/francés (Senior Full-Stack & AI Engineer).",
        "db_path": BASE_DIR / "applications.db",
        "cv_html": BASE_DIR / "Javier_Monterroso_CV_2027.html",
        "cv_pdf": BASE_DIR / "Javier_Monterroso_CV_2027.pdf",
        "cover_letters_dir": BASE_DIR / "cover_letters",
        "contract_default": "CDI",
        "runner": "run_weekly_automation.sh",
    },
    "stage": {
        "key": "stage",
        "label": "Stage / Alternance IA",
        "short_label": "Stage",
        "description": "Prácticas de fin de estudios (6 meses) y Alternance Master IA desde abril 2027 (ECE Paris).",
        "db_path": BASE_DIR / "stage_applications.db",
        "cv_html": BASE_DIR / "Javier_Monterroso_CV_Stage.html",
        "cv_pdf": BASE_DIR / "Javier_Monterroso_CV_Stage.pdf",
        "cover_letters_dir": BASE_DIR / "cover_letters_stage",
        "contract_default": "Stage / Alternance",
        "runner": "run_track.sh stage",
    },
    "student": {
        "key": "student",
        "label": "Job Étudiant / Temps Partiel",
        "short_label": "Job Étudiant",
        "description": "Trabajos de medio tiempo (sábado, domingo y lunes, VLS-TS Étudiant hasta 964h/año).",
        "db_path": BASE_DIR / "student_applications.db",
        "cv_html": BASE_DIR / "Javier_Monterroso_CV_Student.html",
        "cv_pdf": BASE_DIR / "Javier_Monterroso_CV_Student_FR.pdf",
        "cover_letters_dir": BASE_DIR / "cover_letters_student",
        "contract_default": "Contrat Étudiant / Temps Partiel",
        "runner": "run_student_automation.sh",
    },
}


def get_track(track_key: str) -> Dict[str, Any]:
    key = (track_key or "cdi").strip().lower()
    if key not in TRACKS:
        raise ValueError(f"Unknown track '{track_key}'. Expected one of: {', '.join(TRACKS)}")
    return TRACKS[key]


def export_track_summary() -> Dict[str, Dict[str, Any]]:
    """JSON-serializable summary for the web dashboard."""
    out: Dict[str, Dict[str, Any]] = {}
    for key, cfg in TRACKS.items():
        pdf_path: Path = cfg["cv_pdf"]
        html_path: Path = cfg["cv_html"]
        out[key] = {
            "key": key,
            "label": cfg["label"],
            "short_label": cfg["short_label"],
            "description": cfg["description"],
            "db_name": cfg["db_path"].name,
            "db_exists": cfg["db_path"].exists(),
            "cv_html_name": html_path.name,
            "cv_pdf_name": pdf_path.name,
            "cv_pdf_exists": pdf_path.exists(),
            "cv_pdf_size_kb": round(pdf_path.stat().st_size / 1024, 1) if pdf_path.exists() else 0,
            "runner": cfg["runner"],
        }
    return out
