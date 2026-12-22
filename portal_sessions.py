#!/usr/bin/env python3
"""
Shared Portal Session Registry & Manual Login Helper.
Tracks core job-board sessions (WTTJ, LinkedIn, Indeed) plus every external ATS
domain automatically discovered to require an account/login.

Automation scripts call `has_saved_session(domain)` to skip offers on
account-gated domains until the user signs in via the dashboard UI.
"""

import asyncio
import json
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "applications.db"

CORE_PORTALS: List[Dict[str, Any]] = [
    {
        "domain": "welcometothejungle.com",
        "name": "Welcome to the Jungle",
        "login_url": "https://www.welcometothejungle.com/fr/authenticate/signin",
        "backup_file": "wttj_cookies_backup.json",
        "required": 1,
        "source": "core",
    },
    {
        "domain": "linkedin.com",
        "name": "LinkedIn",
        "login_url": "https://www.linkedin.com/login",
        "backup_file": "linkedin_cookies_backup.json",
        "required": 1,
        "source": "core",
    },
    {
        "domain": "indeed.com",
        "name": "Indeed France",
        "login_url": "https://secure.indeed.com/auth",
        "backup_file": "indeed_cookies_backup.json",
        "required": 1,
        "source": "core",
    },
    {
        "domain": "emploi.cea.fr",
        "name": "CEA (Emploi)",
        "login_url": "https://www.emploi.cea.fr/my-account/log-in.aspx",
        "backup_file": "cea_cookies_backup.json",
        "required": 0,
        "source": "core",
    },
    {
        "domain": "jobs.siemens.com",
        "name": "Siemens Careers",
        "login_url": "https://jobs.siemens.com/en_US/externaljobs/Login",
        "backup_file": "siemens_cookies_backup.json",
        "required": 0,
        "source": "core",
    },
    {
        "domain": "talentacquisition.3ds.com",
        "name": "Dassault Systèmes (3DS)",
        "login_url": "https://talentacquisition.3ds.com/careersection/ca/profile.ftl?lang=en",
        "backup_file": "dassault_3ds_cookies_backup.json",
        "required": 0,
        "source": "core",
    },
    {
        "domain": "socgen.taleo.net",
        "name": "Société Générale (Taleo)",
        "login_url": "https://socgen.taleo.net/careersection/sgcareers/profile.ftl?lang=fr-FR&src=CWS-1",
        "backup_file": "societegenerale_cookies_backup.json",
        "required": 0,
        "source": "core",
    },
]

# Track domains where a saved cookie is specifically required to consider logged in
AUTH_COOKIE_HINTS = {
    "linkedin.com": ("li_at",),
    "welcometothejungle.com": ("_wttj_session", "session", "auth", "token", "jwt", "remember"),
    "indeed.com": ("ctk", "sock", "ppid", "surf", "indeed_rcc"),
}


def _slug_domain(domain: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", (domain or "").lower()).strip("_")
    return clean or "portal"


def _backup_filename_for(domain: str) -> str:
    for p in CORE_PORTALS:
        if p["domain"] == domain:
            return p["backup_file"]
    return f"ats_{_slug_domain(domain)}_cookies_backup.json"


def ensure_portal_sessions_table(db_path: Path = DB_PATH) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS portal_sessions (
                domain TEXT PRIMARY KEY,
                name TEXT,
                login_url TEXT,
                backup_file TEXT,
                is_logged_in INTEGER DEFAULT 0,
                cookie_count INTEGER DEFAULT 0,
                required INTEGER DEFAULT 0,
                source TEXT DEFAULT 'auto_discovered',
                last_checked TIMESTAMP,
                last_login TIMESTAMP,
                notes TEXT
            )
            """
        )
        for p in CORE_PORTALS:
            conn.execute(
                """
                INSERT OR IGNORE INTO portal_sessions (domain, name, login_url, backup_file, required, source)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (p["domain"], p["name"], p["login_url"], p["backup_file"], p["required"], p["source"]),
            )
        conn.commit()
    finally:
        conn.close()


def _count_cookies_for_domain(domain: str, backup_file: str) -> int:
    """Count cookies matching domain in the backup file (and workday_* backups if applicable)."""
    candidates = [BASE_DIR / backup_file] if backup_file else []
    candidates.extend(BASE_DIR.glob("*_cookies_backup.json"))
    seen = set()
    dom_low = domain.lower().lstrip("www.")
    matched: List[Dict[str, Any]] = []
    for fp in candidates:
        rp = fp.resolve()
        if rp in seen or not fp.exists():
            continue
        seen.add(rp)
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for c in data:
            cd = (c.get("domain") or "").lower().lstrip(".")
            if cd and (dom_low in cd or cd in dom_low):
                matched.append(c)

    if not matched:
        return 0
    hints = AUTH_COOKIE_HINTS.get(dom_low)
    if hints:
        has_hint = any(
            any(h in (c.get("name") or "").lower() for h in hints) for c in matched
        )
        if not has_hint:
            return 0
    return len(matched)


def register_account_required_domain(
    domain: str,
    login_url: str,
    name: str = "",
    notes: str = "",
    db_path: Path = DB_PATH,
) -> None:
    """Add or update an ATS domain discovered to require login / account creation."""
    dom = (domain or "").lower().strip()
    if not dom:
        return
    ensure_portal_sessions_table(db_path)
    backup_file = _backup_filename_for(dom)
    cookie_cnt = _count_cookies_for_domain(dom, backup_file)
    display_name = name or dom
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO portal_sessions (domain, name, login_url, backup_file, is_logged_in, cookie_count, source, last_checked, notes)
            VALUES (?, ?, ?, ?, ?, ?, 'auto_discovered', datetime('now'), ?)
            ON CONFLICT(domain) DO UPDATE SET
                login_url = COALESCE(NULLIF(excluded.login_url, ''), portal_sessions.login_url),
                notes = COALESCE(NULLIF(excluded.notes, ''), portal_sessions.notes),
                last_checked = datetime('now')
            """,
            (dom, display_name, login_url, backup_file, 1 if cookie_cnt > 0 else 0, cookie_cnt, notes[:240]),
        )
        conn.commit()
    finally:
        conn.close()


def sync_discovered_account_domains(db_path: Path = DB_PATH) -> None:
    """Scan applications.db for [BLOCKER:account_required] rows and ensure every domain is tracked."""
    ensure_portal_sessions_table(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT company, url, notes FROM applications "
            "WHERE status='external_ats_review' AND lower(COALESCE(notes,'')) LIKE '%[blocker:account_required]%'"
        ).fetchall()
        for r in rows:
            notes = r["notes"] or ""
            m = re.search(r"External ATS:\s*(https?://[^\s|]+)", notes)
            target = m.group(1).strip() if m else (r["url"] or "")
            dom = urllib.parse.urlparse(target).netloc.lower()
            if not dom:
                continue
            # Normalize LinkedIn subdomains into core linkedin.com
            if dom.endswith("linkedin.com"):
                continue
            conn.execute(
                """
                INSERT OR IGNORE INTO portal_sessions (domain, name, login_url, backup_file, required, source, notes)
                VALUES (?, ?, ?, ?, 0, 'auto_discovered', ?)
                """,
                (dom, f"{r['company']} ({dom})", target, _backup_filename_for(dom), notes[:200]),
            )
        conn.commit()
    finally:
        conn.close()


def refresh_cookie_statuses(db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    """Sync discovered account domains and recompute cookie-backed login status."""
    sync_discovered_account_domains(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM portal_sessions ORDER BY required DESC, source ASC, domain ASC").fetchall()
        # Count pending offers per domain
        pending_rows = conn.execute(
            "SELECT url, notes FROM applications WHERE status IN ('external_ats_review', 'discovered', 'cover_letter_ready')"
        ).fetchall()
        pending_by_dom: Dict[str, int] = {}
        for pr in pending_rows:
            notes = pr["notes"] or ""
            m = re.search(r"External ATS:\s*(https?://[^\s|]+)", notes)
            u = m.group(1).strip() if m else (pr["url"] or "")
            d = urllib.parse.urlparse(u).netloc.lower()
            if d:
                pending_by_dom[d] = pending_by_dom.get(d, 0) + 1

        out: List[Dict[str, Any]] = []
        for r in rows:
            dom = r["domain"]
            backup_file = r["backup_file"] or _backup_filename_for(dom)
            cnt = _count_cookies_for_domain(dom, backup_file)
            is_in = 1 if cnt > 0 else 0
            conn.execute(
                "UPDATE portal_sessions SET is_logged_in=?, cookie_count=?, last_checked=datetime('now') WHERE domain=?",
                (is_in, cnt, dom),
            )
            # Match exact domain or subdomain pending counts
            p_cnt = sum(v for k, v in pending_by_dom.items() if dom in k or k in dom)
            out.append({
                "domain": dom,
                "name": r["name"] or dom,
                "login_url": r["login_url"] or f"https://{dom}",
                "backup_file": backup_file,
                "is_logged_in": bool(is_in),
                "cookie_count": cnt,
                "required": bool(r["required"]),
                "source": r["source"] or "auto_discovered",
                "last_checked": r["last_checked"] or "",
                "last_login": r["last_login"] or "",
                "pending_count": p_cnt,
                "notes": r["notes"] or "",
            })
        conn.commit()
        return out
    finally:
        conn.close()


def has_saved_session(domain: str, db_path: Path = DB_PATH) -> bool:
    """Returns True if the domain has saved session cookies on disk."""
    dom = (domain or "").lower().strip()
    if not dom:
        return False
    backup = _backup_filename_for(dom)
    return _count_cookies_for_domain(dom, backup) > 0


async def open_login_window_and_save(domain: str, timeout_seconds: int = 300, db_path: Path = DB_PATH) -> Dict[str, Any]:
    """
    Opens a visible browser window for the user to log in manually to `domain`,
    waits until cookies are saved (or browser closed / timeout), and persists
    them into `<backup_file>` + updates `portal_sessions`.
    """
    from playwright.async_api import async_playwright
    from wttj_form_autofill import USER_DATA_DIR, get_browser

    ensure_portal_sessions_table(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM portal_sessions WHERE domain = ?", (domain,)).fetchone()
    conn.close()
    if not row:
        return {"ok": False, "error": f"Unknown domain: {domain}"}

    login_url = row["login_url"] or f"https://{domain}"
    backup_file = row["backup_file"] or _backup_filename_for(domain)
    backup_path = BASE_DIR / backup_file
    dom_key = domain.lower().lstrip("www.")

    saved_count = 0
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=get_browser(),
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            viewport={"width": 1280, "height": 860},
        )
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(login_url, wait_until="domcontentloaded", timeout=35000)
            elapsed = 0
            while elapsed < timeout_seconds:
                if context.is_closed() if hasattr(context, "is_closed") else False:
                    break
                if not context.pages:
                    break
                await asyncio.sleep(3)
                elapsed += 3
                try:
                    all_cookies = await context.cookies()
                except Exception:
                    break
                dom_cookies = [
                    c for c in all_cookies
                    if dom_key in (c.get("domain") or "").lower()
                ]
                if dom_cookies:
                    backup_path.write_text(json.dumps(dom_cookies, indent=2), encoding="utf-8")
                    saved_count = len(dom_cookies)
            # Final snapshot before closing
            try:
                all_cookies = await context.cookies()
                dom_cookies = [c for c in all_cookies if dom_key in (c.get("domain") or "").lower()]
                if dom_cookies:
                    backup_path.write_text(json.dumps(dom_cookies, indent=2), encoding="utf-8")
                    saved_count = len(dom_cookies)
            except Exception:
                pass
        finally:
            try:
                await context.close()
            except Exception:
                pass

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE portal_sessions SET is_logged_in=?, cookie_count=?, last_checked=datetime('now'), last_login=CASE WHEN ?>0 THEN datetime('now') ELSE last_login END WHERE domain=?",
            (1 if saved_count > 0 else 0, saved_count, saved_count, domain),
        )
        conn.commit()
    finally:
        conn.close()

    return {"ok": saved_count > 0, "domain": domain, "cookie_count": saved_count, "backup_file": backup_file}
