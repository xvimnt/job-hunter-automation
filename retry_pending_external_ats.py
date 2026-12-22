#!/usr/bin/env python3
"""
Reusable Retry & Sweep Script for pending offers in applications.db.
Handles:
1. Non-CAPTCHA `external_ats_review` offers whose domain has a registered ATSHandler
   (Teamtailor, Ashby, Lever, Greenhouse, Nicoka, TzPortal, JobpostingPro, MatadorWP, etc.).
2. `cover_letter_ready` offers on Welcome to the Jungle (native form) and HelloWork.
3. Cleanly marks confirmed 404 / expired postings as `status='closed'`.
4. Marks `status='applied'` ONLY after official submission confirmation.
5. Leaves CAPTCHA/anti-bot/login walls untouched in `external_ats_review`.
"""

import asyncio
import json
import sqlite3
import urllib.parse
from pathlib import Path
from playwright.async_api import async_playwright

from ats_handlers.registry import ATSRegistry
from ats_handlers.blocker_detector import detect_blocker
from portal_sessions import has_saved_session, register_account_required_domain
from unified_ats_orchestrator import process_wttj_offer, load_saved_session_cookies
from wttj_form_autofill import CV_PATH, DB_PATH, USER_DATA_DIR, get_browser

BASE_DIR = Path(__file__).resolve().parent
PROFILE_PATH = BASE_DIR / "candidate_profile.json"
CANDIDATE = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))

CAPTCHA_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "turnstile",
    "datadome",
    "cloudflare",
    "security verification",
)


def _extract_target_url(url: str, notes: str) -> str:
    n = notes or ""
    if "External ATS: " in n:
        return n.split("External ATS: ")[1].split(" |")[0].strip()
    if "Direct External ATS link: " in n:
        return n.split("Direct External ATS link: ")[1].split(" |")[0].strip()
    return url or ""


def _read_cover_letter(cl_path: str) -> str:
    if not cl_path:
        return ""
    p = Path(cl_path)
    if not p.is_absolute():
        p = BASE_DIR / p
    return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""


def _is_captcha_blocked(notes: str) -> bool:
    n = (notes or "").lower()
    return any(k in n for k in CAPTCHA_MARKERS)


async def run_retry(limit: int = 30) -> None:
    reg = ATSRegistry(DB_PATH, CANDIDATE, CV_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 1. Mark clearly dead/404 links that we already verified can be retried cleanly
    rows_ext = conn.execute(
        "SELECT id, platform, company, title, url, cover_letter_path, notes "
        "FROM applications WHERE status='external_ats_review' ORDER BY match_score DESC"
    ).fetchall()
    rows_cl = conn.execute(
        "SELECT id, platform, company, title, url, cover_letter_path, notes "
        "FROM applications WHERE status='cover_letter_ready' AND platform='Welcome to the Jungle' "
        "ORDER BY match_score DESC"
    ).fetchall()

    print(f"=== RETRY PENDING SWEEP | WTTJ ready={len(rows_cl)} | external_ats_review={len(rows_ext)} ===", flush=True)

    applied_count = 0
    closed_count = 0
    attempted = 0

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=get_browser(),
            headless=True,
            args=["--headless=new", "--disable-blink-features=AutomationControlled", "--no-sandbox"],
            viewport={"width": 1280, "height": 900},
        )
        await load_saved_session_cookies(context)
        while len(context.pages) > 1:
            await context.pages[-1].close()
        page = context.pages[0] if context.pages else await context.new_page()

        # A. WTTJ cover_letter_ready offers
        for r in rows_cl:
            if attempted >= limit:
                break
            attempted += 1
            cl_text = _read_cover_letter(r["cover_letter_path"] or "")
            print(f"\n🎯 [WTTJ READY] {r['company']} — {r['title']}", flush=True)
            try:
                await process_wttj_offer(
                    context,
                    page,
                    reg,
                    r["id"],
                    r["company"],
                    r["title"],
                    r["url"],
                    cl_text,
                )
            except Exception as e:
                print(f"  ⚠️ WTTJ error: {e}", flush=True)

        # B. Non-CAPTCHA external_ats_review with registered handler
        for r in rows_ext:
            if attempted >= limit:
                break
            notes = r["notes"] or ""
            if _is_captcha_blocked(notes):
                continue
            target_url = _extract_target_url(r["url"] or "", notes)
            dom = urllib.parse.urlparse(target_url).netloc.lower()
            # Skip domains known to require an account when no saved session exists
            if "[blocker:account_required]" in notes.lower() and not has_saved_session(dom, DB_PATH):
                register_account_required_domain(dom, target_url, name=f"{r['company']} ({dom})", notes=notes, db_path=DB_PATH)
                print(f"  ⏭️ [SKIP NO SESSION] {r['company']} ({dom}) — sin sesión guardada, queda pendiente.", flush=True)
                continue
            handler = reg.get_handler(target_url)
            if not handler:
                continue
            # Skip already-known closed/404 or Teamtailor/Lever/Ashby repeats only if you pass a filter;
            # here we target newly-wired or un-attempted Direct External ATS link rows first.
            if (
                "Direct External ATS link:" not in notes
                and dom not in ("careers.iadvize.com", "bpi.tzportal.io", "fabriq.homerun.co")
            ):
                continue

            attempted += 1
            cl_text = _read_cover_letter(r["cover_letter_path"] or "")
            print(f"\n==> [{handler.ats_name}] {r['company']} — {r['title']} ({target_url[:80]})", flush=True)
            ok, msg = await handler.apply(
                page,
                {
                    "id": r["id"],
                    "company": r["company"],
                    "title": r["title"],
                    "url": r["url"],
                    "apply_url": target_url,
                },
                cl_text,
            )
            print(f"    RESULT: ok={ok} | {msg}", flush=True)
            if ok:
                applied_count += 1
                conn.execute(
                    "UPDATE applications SET status='applied', applied_at=datetime('now'), notes=? WHERE id=?",
                    (f"Applied via {handler.ats_name}: {msg}", r["id"]),
                )
                conn.commit()
                reg.record_domain(dom, handler.ats_name, f"{handler.ats_name.lower()}.py", success=True, notes=msg[:200])
            elif any(m in msg.lower() for m in ("closed", "404", "no longer available", "not found", "expired")):
                closed_count += 1
                conn.execute(
                    "UPDATE applications SET status='closed', notes=? WHERE id=?",
                    (msg, r["id"]),
                )
                conn.commit()
            else:
                # Inspect the live page right after failure to tag the real blocker precisely
                blk = await detect_blocker(page)
                kind = blk["kind"]
                reason = blk["reason"]
                if kind == "closed":
                    closed_count += 1
                    conn.execute(
                        "UPDATE applications SET status='closed', notes=? WHERE id=?",
                        (f"{reason} | {msg}", r["id"]),
                    )
                else:
                    tag = f"[BLOCKER:{kind}]"
                    if kind == "account_required":
                        register_account_required_domain(dom, target_url, name=f"{r['company']} ({dom})", notes=reason, db_path=DB_PATH)
                    conn.execute(
                        "UPDATE applications SET notes=? WHERE id=?",
                        (f"External ATS: {target_url} | {tag} {reason} | {msg}", r["id"]),
                    )
                conn.commit()
                print(f"    CLASSIFIER: {kind} — {reason}", flush=True)

        await context.close()

    conn.close()
    print(f"\n=== RETRY COMPLETE | attempted={attempted} | applied+={applied_count} | closed+={closed_count} ===", flush=True)


if __name__ == "__main__":
    asyncio.run(run_retry())
