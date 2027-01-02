#!/usr/bin/env python3
"""
Sync all 3 local Job Hunter SQLite DBs (CDI, Stage, Student) into Cold Reach CRM's
Supabase project (`public.job_applications`) via PostgREST upsert.

Requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in environment or `.env`.
"""

import os
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional

import httpx

BASE_DIR = Path(__file__).resolve().parent
DBS = {
    "cdi": BASE_DIR / "applications.db",
    "stage": BASE_DIR / "stage_applications.db",
    "student": BASE_DIR / "student_applications.db",
}


def load_env() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def infer_category(track: str, contract: str, title: str) -> str:
    c = (contract or "").lower()
    t = (title or "").lower()
    if any(k in c or k in t for k in ("alternance", "alternant", "apprentissage", "apprentice")):
        return "Alternance"
    if any(k in c or k in t for k in ("stage", "stagiaire", "internship", "intern ")):
        return "Stage"
    if any(k in c for k in ("étudiant", "etudiant", "temps partiel", "part-time", "part time")) or (
        track == "student" and "full_time" not in c and "cdi" not in c
    ):
        return "Temps partiel / Étudiant"
    if any(k in c for k in ("temporary", "cdd", "interim", "intérim", "freelance", "contract")):
        return "CDD / Temporal"
    if "cdi" in c or "full_time" in c or track == "cdi":
        return "CDI"
    return contract or "Autre"


def extract_ext_url(notes: str) -> Optional[str]:
    if not notes:
        return None
    m = re.search(r"External ATS:\s*(https?://[^\s|]+)", notes)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"Direct (?:External ATS link|Apply URL):\s*(https?://[^\s|]+)", notes)
    if m2:
        return m2.group(1).strip()
    return None


def infer_blocker(status: str, notes: str) -> str:
    n = (notes or "").lower()
    if status == "applied":
        return "none"
    if status == "closed":
        return "closed"
    if "[blocker:rate_limit]" in n:
        return "rate_limit"
    if "[blocker:email_code]" in n:
        return "email_code"
    if "[blocker:captcha]" in n:
        return "captcha"
    if "[blocker:account_required]" in n:
        return "account"
    if any(k in n for k in ("captcha", "recaptcha", "hcaptcha", "turnstile", "datadome", "cloudflare", "security verification")):
        return "captcha"
    if any(k in n for k in ("login", "sign in", "compte", "account", "connexion", "verify your account")):
        return "account"
    if any(k in n for k in ("validation error", "missing fields", "blocked:", "submit blocked", "required manual")):
        return "validation"
    if status == "external_ats_review":
        return "external"
    return "none"


def build_payload() -> List[Dict]:
    valid_statuses = {"discovered", "cover_letter_ready", "applied", "external_ats_review", "closed"}
    out: List[Dict] = []
    for track, db_path in DBS.items():
        if not db_path.exists():
            continue
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        rows = con.execute("SELECT * FROM applications").fetchall()
        con.close()
        for r in rows:
            st = r["status"] if r["status"] in valid_statuses else "discovered"
            notes = (r["notes"] or "").replace("\x00", "")
            ext_url = extract_ext_url(notes)
            dom = urllib.parse.urlparse(ext_url or (r["url"] or "")).netloc.lower()
            aa = (r["applied_at"] or "").strip() or None
            try:
                ms = int(float(r["match_score"] or 0))
            except Exception:
                ms = 0
            out.append({
                "track": track,
                "id": r["id"],
                "platform": r["platform"] or "",
                "company": r["company"] or "",
                "title": r["title"] or "",
                "location": r["location"] or "",
                "contract": r["contract"] or "",
                "category": infer_category(track, r["contract"], r["title"]),
                "url": r["url"] or "",
                "external_url": ext_url,
                "domain": dom,
                "status": st,
                "blocker": infer_blocker(st, notes),
                "match_score": ms,
                "cover_letter_path": r["cover_letter_path"] or "",
                "cover_letter_text": "",
                "notes": notes,
                "applied_at": aa,
                "source_created_at": str(r["created_at"] or ""),
            })
    return out


def main() -> None:
    load_env()
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise SystemExit(
            "Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY. "
            "Set them in .env or environment before running sync_to_supabase.py."
        )

    rows = build_payload()
    print(f"Syncing {len(rows)} job_applications rows to {url} ...")
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    endpoint = f"{url}/rest/v1/job_applications?on_conflict=track,id"
    batch_size = 100
    with httpx.Client(timeout=30) as client:
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            resp = client.post(endpoint, headers=headers, json=batch)
            if resp.status_code not in (200, 201, 204):
                raise SystemExit(f"Batch {i//batch_size + 1} failed ({resp.status_code}): {resp.text[:300]}")
            print(f"  Batch {i//batch_size + 1}: {len(batch)} rows upserted ({resp.status_code})")
    print(f"Done! Synced {len(rows)} rows to Supabase.")


if __name__ == "__main__":
    main()
