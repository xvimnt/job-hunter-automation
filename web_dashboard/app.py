#!/usr/bin/env python3
"""
Lightweight local Web Dashboard for Javier Monterroso's Job Hunter Agent.
Serves a paginated, filterable table over applications.db and student_applications.db,
with cover letter preview, direct ATS links, and manual status/note editing.
"""

import asyncio
import json
import os
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from portal_sessions import open_login_window_and_save, refresh_cookie_statuses
from tracks import TRACKS, export_track_summary

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_PATH = BASE_DIR / "candidate_profile.json"
_ACTIVE_LOGINS: Dict[str, asyncio.Task] = {}
DBS = {
    "main": BASE_DIR / "applications.db",
    "stage": BASE_DIR / "stage_applications.db",
    "student": BASE_DIR / "student_applications.db",
}
INDEX_HTML = Path(__file__).resolve().parent / "index.html"

VALID_STATUSES = {"discovered", "cover_letter_ready", "applied", "external_ats_review", "closed"}


def _infer_category(db_key: str, contract: str, title: str) -> str:
    c = (contract or "").lower()
    t = (title or "").lower()
    if any(k in c or k in t for k in ("alternance", "alternant", "apprentissage", "apprentice")):
        return "Alternance"
    if any(k in c or k in t for k in ("stage", "stagiaire", "internship", "intern ")):
        return "Stage"
    if any(k in c for k in ("étudiant", "etudiant", "temps partiel", "part-time", "part time")) or (
        db_key == "student" and "full_time" not in c and "cdi" not in c
    ):
        return "Temps partiel / Étudiant"
    if any(k in c for k in ("temporary", "cdd", "interim", "intérim", "freelance", "contract")):
        return "CDD / Temporal"
    if "cdi" in c or "full_time" in c or db_key == "main":
        return "CDI"
    return contract or "Autre"


def _extract_external_url(notes: str, fallback_url: str) -> Optional[str]:
    if not notes:
        return None
    m = re.search(r"External ATS:\s*(https?://[^\s|]+)", notes)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"Direct (?:External ATS link|Apply URL):\s*(https?://[^\s|]+)", notes)
    if m2:
        return m2.group(1).strip()
    return None


def _infer_blocker(status: str, notes: str) -> str:
    n = (notes or "").lower()
    if status == "applied":
        return "none"
    if status == "closed":
        return "closed"
    if "[blocker:captcha]" in n:
        return "captcha"
    if "[blocker:account_required]" in n:
        return "account"
    if any(k in n for k in ("captcha", "recaptcha", "hcaptcha", "turnstile", "datadome", "cloudflare", "security verification")):
        return "captcha"
    if any(k in n for k in ("login", "sign in", "compte", "account", "connexion", "verify your account", "creacion de cuenta")):
        return "account"
    if any(k in n for k in ("validation error", "blocked:", "submit blocked", "required manual")):
        return "validation"
    if status == "external_ats_review":
        return "external"
    return "none"


def _load_all_rows() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for db_key, db_path in DBS.items():
        if not db_path.exists():
            continue
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(
                "SELECT id, platform, company, title, location, contract, url, status, match_score, "
                "cover_letter_path, applied_at, created_at, notes FROM applications"
            )
            for r in cur.fetchall():
                notes = r["notes"] or ""
                cl_path_str = r["cover_letter_path"] or ""
                has_cl = False
                if cl_path_str:
                    p = Path(cl_path_str)
                    if not p.is_absolute():
                        p = BASE_DIR / p
                    has_cl = p.exists() and p.is_file()
                ext_url = _extract_external_url(notes, r["url"] or "")
                domain_src = ext_url or (r["url"] or "")
                domain = urllib.parse.urlparse(domain_src).netloc.lower()
                items.append({
                    "db": db_key,
                    "id": r["id"],
                    "platform": r["platform"] or "",
                    "company": r["company"] or "",
                    "title": r["title"] or "",
                    "location": r["location"] or "",
                    "contract": r["contract"] or "",
                    "category": _infer_category(db_key, r["contract"] or "", r["title"] or ""),
                    "url": r["url"] or "",
                    "external_url": ext_url,
                    "domain": domain,
                    "status": r["status"] or "discovered",
                    "blocker": _infer_blocker(r["status"] or "", notes),
                    "match_score": r["match_score"] if r["match_score"] is not None else 0,
                    "has_cover_letter": has_cl,
                    "cover_letter_name": Path(cl_path_str).name if cl_path_str else "",
                    "applied_at": r["applied_at"] or "",
                    "created_at": r["created_at"] or "",
                    "notes": notes,
                })
        finally:
            conn.close()
    return items


async def index(request: Request):
    return FileResponse(INDEX_HTML)


async def api_stats(request: Request):
    rows = _load_all_rows()
    by_status: Dict[str, int] = {}
    by_category: Dict[str, int] = {}
    by_platform: Dict[str, int] = {}
    by_blocker: Dict[str, int] = {}
    with_cl = 0
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_category[r["category"]] = by_category.get(r["category"], 0) + 1
        by_platform[r["platform"]] = by_platform.get(r["platform"], 0) + 1
        by_blocker[r["blocker"]] = by_blocker.get(r["blocker"], 0) + 1
        if r["has_cover_letter"]:
            with_cl += 1
    return JSONResponse({
        "total": len(rows),
        "with_cover_letter": with_cl,
        "by_status": by_status,
        "by_category": by_category,
        "by_platform": by_platform,
        "by_blocker": by_blocker,
    })


async def api_applications(request: Request):
    qp = request.query_params
    q = (qp.get("q") or "").strip().lower()
    db_filter = (qp.get("db") or "").strip().lower()
    category = (qp.get("category") or "").strip()
    status = (qp.get("status") or "").strip()
    blocker = (qp.get("blocker") or "").strip()
    platform = (qp.get("platform") or "").strip()
    has_cl = (qp.get("has_cl") or "").strip().lower()
    sort_by = qp.get("sort") or "created_at"
    sort_dir = (qp.get("dir") or "desc").lower()
    try:
        page = max(1, int(qp.get("page") or "1"))
    except ValueError:
        page = 1
    try:
        page_size = min(200, max(5, int(qp.get("page_size") or "25")))
    except ValueError:
        page_size = 25

    rows = _load_all_rows()
    filtered = []
    for r in rows:
        if db_filter and r["db"] != db_filter:
            continue
        if category and r["category"] != category:
            continue
        if status and r["status"] != status:
            continue
        if blocker and r["blocker"] != blocker:
            continue
        if platform and r["platform"] != platform:
            continue
        if has_cl == "yes" and not r["has_cover_letter"]:
            continue
        if has_cl == "no" and r["has_cover_letter"]:
            continue
        if q:
            hay = " ".join([
                r["company"], r["title"], r["location"], r["platform"],
                r["category"], r["notes"], r["domain"], r["url"],
            ]).lower()
            if q not in hay:
                continue
        filtered.append(r)

    allowed_sorts = {"match_score", "created_at", "applied_at", "company", "title", "status", "category", "platform"}
    if sort_by not in allowed_sorts:
        sort_by = "created_at"
    reverse = sort_dir != "asc"
    filtered.sort(
        key=lambda x: (x[sort_by] if isinstance(x[sort_by], (int, float)) else (x[sort_by] or "").lower()),
        reverse=reverse,
    )

    total = len(filtered)
    total_pages = max(1, (total + page_size - 1) // page_size)
    if page > total_pages:
        page = total_pages
    start = (page - 1) * page_size
    return JSONResponse({
        "items": filtered[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    })


async def api_update_application(request: Request):
    body = await request.json()
    db_key = (body.get("db") or "main").strip().lower()
    job_id = body.get("id")
    if db_key not in DBS or not DBS[db_key].exists() or not job_id:
        return JSONResponse({"error": "Invalid db or id"}, status_code=400)

    new_status = body.get("status")
    new_notes = body.get("notes")
    if new_status is not None and new_status not in VALID_STATUSES:
        return JSONResponse({"error": f"Invalid status: {new_status}"}, status_code=400)

    conn = sqlite3.connect(DBS[db_key])
    try:
        if new_status is not None and new_notes is not None:
            if new_status == "applied":
                conn.execute(
                    "UPDATE applications SET status = ?, notes = ?, applied_at = COALESCE(applied_at, datetime('now')) WHERE id = ?",
                    (new_status, new_notes, job_id),
                )
            else:
                conn.execute(
                    "UPDATE applications SET status = ?, notes = ? WHERE id = ?",
                    (new_status, new_notes, job_id),
                )
        elif new_status is not None:
            if new_status == "applied":
                conn.execute(
                    "UPDATE applications SET status = ?, applied_at = COALESCE(applied_at, datetime('now')) WHERE id = ?",
                    (new_status, job_id),
                )
            else:
                conn.execute(
                    "UPDATE applications SET status = ? WHERE id = ?",
                    (new_status, job_id),
                )
        elif new_notes is not None:
            conn.execute("UPDATE applications SET notes = ? WHERE id = ?", (new_notes, job_id))
        conn.commit()
        cur = conn.execute(
            "SELECT status, notes, applied_at FROM applications WHERE id = ?", (job_id,)
        ).fetchone()
        if not cur:
            return JSONResponse({"error": "Job not found"}, status_code=404)
        return JSONResponse({
            "ok": True,
            "status": cur[0],
            "notes": cur[1] or "",
            "applied_at": cur[2] or "",
            "blocker": _infer_blocker(cur[0] or "", cur[1] or ""),
        })
    finally:
        conn.close()


async def api_cover_letter(request: Request):
    db_key = (request.query_params.get("db") or "main").strip().lower()
    job_id = request.query_params.get("id") or ""
    if db_key not in DBS or not DBS[db_key].exists() or not job_id:
        return JSONResponse({"error": "Invalid db or id"}, status_code=400)

    conn = sqlite3.connect(DBS[db_key])
    try:
        row = conn.execute(
            "SELECT company, title, cover_letter_path FROM applications WHERE id = ?", (job_id,)
        ).fetchone()
    finally:
        conn.close()

    if not row or not row[2]:
        return JSONResponse({"error": "Cover letter not found"}, status_code=404)

    cl_path = Path(row[2])
    if not cl_path.is_absolute():
        cl_path = BASE_DIR / cl_path
    resolved = cl_path.resolve()
    if BASE_DIR.resolve() not in resolved.parents or not resolved.exists():
        return JSONResponse({"error": "Cover letter file unavailable"}, status_code=404)

    return JSONResponse({
        "company": row[0] or "",
        "title": row[1] or "",
        "filename": resolved.name,
        "content": resolved.read_text(encoding="utf-8", errors="replace"),
    })


async def api_sessions(request: Request):
    items = refresh_cookie_statuses(DBS["main"])
    active = [d for d, t in _ACTIVE_LOGINS.items() if not t.done()]
    for item in items:
        item["login_in_progress"] = item["domain"] in active
    return JSONResponse({
        "items": items,
        "total": len(items),
        "logged_in": sum(1 for i in items if i["is_logged_in"]),
        "missing": sum(1 for i in items if not i["is_logged_in"]),
        "active_logins": active,
    })


async def api_session_login(request: Request):
    body = await request.json()
    domain = (body.get("domain") or "").strip().lower()
    if not domain:
        return JSONResponse({"error": "Missing domain"}, status_code=400)
    existing = _ACTIVE_LOGINS.get(domain)
    if existing and not existing.done():
        return JSONResponse({"ok": True, "status": "already_open", "domain": domain})
    task = asyncio.create_task(open_login_window_and_save(domain, timeout_seconds=300, db_path=DBS["main"]))
    _ACTIVE_LOGINS[domain] = task
    return JSONResponse({"ok": True, "status": "launched", "domain": domain})


async def api_get_profile(request: Request):
    if not PROFILE_PATH.exists():
        return JSONResponse({"profile": {}})
    data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    # Omit portal_credentials passwords from the UI editor payload
    safe = {k: v for k, v in data.items() if k != "portal_credentials"}
    return JSONResponse({"profile": safe})


async def api_save_profile(request: Request):
    body = await request.json()
    updates = body.get("profile")
    if not isinstance(updates, dict):
        return JSONResponse({"error": "Invalid profile payload"}, status_code=400)
    existing = json.loads(PROFILE_PATH.read_text(encoding="utf-8")) if PROFILE_PATH.exists() else {}
    # Preserve portal_credentials untouched
    creds = existing.get("portal_credentials")
    merged = {k: v for k, v in updates.items() if k != "portal_credentials"}
    if creds is not None:
        merged["portal_credentials"] = creds
    PROFILE_PATH.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return JSONResponse({"ok": True})


def _resolve_cv_paths(track_key: str) -> Tuple[str, Path, Path]:
    key = (track_key or "cdi").strip().lower()
    if key not in TRACKS:
        key = "cdi"
    cfg = TRACKS[key]
    return key, cfg["cv_html"], cfg["cv_pdf"]


async def api_tracks(request: Request):
    return JSONResponse({"tracks": export_track_summary()})


async def api_get_cv_html(request: Request):
    key, html_path, pdf_path = _resolve_cv_paths(request.query_params.get("track") or "cdi")
    html = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
    size_kb = round(pdf_path.stat().st_size / 1024, 1) if pdf_path.exists() else 0
    return JSONResponse({
        "track": key,
        "label": TRACKS[key]["label"],
        "description": TRACKS[key]["description"],
        "html": html,
        "html_filename": html_path.name,
        "pdf_exists": pdf_path.exists(),
        "pdf_size_kb": size_kb,
        "pdf_filename": pdf_path.name,
    })


async def api_save_cv_html(request: Request):
    body = await request.json()
    key, html_path, pdf_path = _resolve_cv_paths(body.get("track") or request.query_params.get("track") or "cdi")
    html = body.get("html")
    if not isinstance(html, str) or not html.strip():
        return JSONResponse({"error": "Empty HTML content"}, status_code=400)
    html_path.write_text(html, encoding="utf-8")
    try:
        from playwright.async_api import async_playwright
        from pypdf import PdfReader

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(html_path.as_uri(), wait_until="networkidle")
            await page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
            )
            await browser.close()
        pages = len(PdfReader(str(pdf_path)).pages)
        size_kb = round(pdf_path.stat().st_size / 1024, 1)
        return JSONResponse({"ok": True, "track": key, "pdf_filename": pdf_path.name, "pages": pages, "pdf_size_kb": size_kb})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


async def api_get_cv_pdf(request: Request):
    _, _, pdf_path = _resolve_cv_paths(request.query_params.get("track") or "cdi")
    if not pdf_path.exists():
        return Response("CV PDF not found", status_code=404)
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=pdf_path.name,
        content_disposition_type="inline",
    )


routes = [
    Route("/", index, methods=["GET"]),
    Route("/api/stats", api_stats, methods=["GET"]),
    Route("/api/tracks", api_tracks, methods=["GET"]),
    Route("/api/applications", api_applications, methods=["GET"]),
    Route("/api/applications", api_update_application, methods=["PATCH"]),
    Route("/api/cover-letter", api_cover_letter, methods=["GET"]),
    Route("/api/sessions", api_sessions, methods=["GET"]),
    Route("/api/sessions/login", api_session_login, methods=["POST"]),
    Route("/api/profile", api_get_profile, methods=["GET"]),
    Route("/api/profile", api_save_profile, methods=["PUT"]),
    Route("/api/cv", api_get_cv_html, methods=["GET"]),
    Route("/api/cv", api_save_cv_html, methods=["PUT"]),
    Route("/api/cv/pdf", api_get_cv_pdf, methods=["GET"]),
]

app = Starlette(routes=routes)
