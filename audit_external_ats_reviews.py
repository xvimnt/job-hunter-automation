#!/usr/bin/env python3
"""
False-Positive Auditor for `external_ats_review` rows.

Re-inspects `external_ats_review` entries using live DOM checks (`blocker_detector.detect_blocker`)
to catch:
  - Expired / removed postings -> marks `status='closed'`
  - Hidden/invisible CAPTCHA iframes or stale tags on genuinely open forms -> tags `[AUDIT:false_positive_open_form]`
  - Misclassified blockers (e.g. login wall tagged as captcha or vice versa) -> updates blocker tag cleanly

Strictly read-only against CAPTCHAs/anti-bot challenges (never clicks, solves, or bypasses them).
Uses an ephemeral headless browser so it never locks `browser_user_data`.
"""

import argparse
import asyncio
import os
import re
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List

from playwright.async_api import async_playwright

from ats_handlers.blocker_detector import detect_blocker
from wttj_form_autofill import get_browser

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = Path(os.environ.get("JOB_HUNTER_DB_PATH", str(BASE_DIR / "applications.db")))

# Skip domains that are rate-limited or require authenticated LinkedIn sessions
SKIP_DOMAINS = ("linkedin.com",)


def _extract_target_url(url: str, notes: str) -> str:
    m = re.search(r"External ATS:\s*(https?://[^\s|]+)", notes or "")
    return m.group(1).strip() if m else (url or "").strip()


def _load_candidates(db_path: Path, limit: int) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, company, title, url, notes, match_score
            FROM applications
            WHERE status = 'external_ats_review'
              AND lower(COALESCE(notes, '')) NOT LIKE '%[blocker:rate_limit]%'
              AND lower(COALESCE(notes, '')) NOT LIKE '%[audit:false_positive_open_form]%'
            ORDER BY
              CASE WHEN lower(COALESCE(notes, '')) NOT LIKE '%[blocker:%' THEN 0 ELSE 1 END,
              match_score DESC
            """
        ).fetchall()
    finally:
        conn.close()

    out: List[Dict[str, Any]] = []
    for r in rows:
        target = _extract_target_url(r["url"] or "", r["notes"] or "")
        if not target.startswith("http"):
            continue
        dom = urllib.parse.urlparse(target).netloc.lower()
        if any(s in dom for s in SKIP_DOMAINS):
            continue
        out.append({
            "id": r["id"],
            "company": r["company"] or "",
            "title": r["title"] or "",
            "domain": dom,
            "target_url": target,
            "notes": r["notes"] or "",
        })
        if len(out) >= limit:
            break
    return out


def _clean_tag_notes(notes: str, new_tag: str) -> str:
    base = re.sub(r"\s*\|\s*\[(?:BLOCKER|AUDIT):[^\]]+\][^\n|]*", "", notes or "").strip()
    base = re.sub(r"\[(?:BLOCKER|AUDIT):[^\]]+\]\s*", "", base).strip()
    return f"{base} | {new_tag}"[:320] if base else new_tag[:320]


def _update_row(db_path: Path, job_id: str, status: str, notes: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE applications SET status = ?, notes = ? WHERE id = ?", (status, notes, job_id))
        conn.commit()
    finally:
        conn.close()


async def run_audit(db_path: Path, limit: int) -> Dict[str, int]:
    items = _load_candidates(db_path, limit)
    stats = {"checked": 0, "closed": 0, "false_positive_open": 0, "captcha": 0, "account_required": 0, "errors": 0}
    if not items:
        print(f"🔎 [AUDIT] Sin candidatos en {db_path.name}.", flush=True)
        return stats

    print(f"🔎 [AUDIT] Auditando {len(items)} filas external_ats_review en {db_path.name}...", flush=True)
    browser_exe = get_browser()
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=browser_exe,
            headless=True,
            args=["--headless=new", "--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, locale="fr-FR")
        page = await ctx.new_page()

        for idx, it in enumerate(items, 1):
            stats["checked"] += 1
            old_notes = it["notes"]
            try:
                resp = await page.goto(it["target_url"], wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(2.0)
                http_status = resp.status if resp else 0
                if http_status == 404:
                    _update_row(db_path, it["id"], "closed", _clean_tag_notes(old_notes, f"Closed: HTTP 404 ({it['domain']})"))
                    stats["closed"] += 1
                    print(f"  [{idx}/{len(items)}] ⚪ CLOSED (404): {it['company']} ({it['domain']})", flush=True)
                    continue
                if http_status == 403:
                    res = {"kind": "captcha", "reason": f"HTTP 403 anti-bot/WAF on {it['domain']}"}
                else:
                    res = await detect_blocker(page)

                kind = res.get("kind", "")
                reason = res.get("reason", "")
                if kind == "closed":
                    _update_row(db_path, it["id"], "closed", _clean_tag_notes(old_notes, f"Closed: {reason}"))
                    stats["closed"] += 1
                    print(f"  [{idx}/{len(items)}] ⚪ CLOSED: {it['company']} ({reason})", flush=True)
                elif kind == "form_actionable":
                    # Only flag if it previously had a blocker tag or wasn't marked yet
                    _update_row(
                        db_path,
                        it["id"],
                        "external_ats_review",
                        _clean_tag_notes(old_notes, f"[AUDIT:false_positive_open_form] Open form verified on {it['domain']}; needs handler/field check"),
                    )
                    stats["false_positive_open"] += 1
                    print(f"  [{idx}/{len(items)}] 🟢 FALSE POSITIVE (OPEN FORM): {it['company']} ({it['domain']})", flush=True)
                elif kind == "captcha":
                    _update_row(db_path, it["id"], "external_ats_review", _clean_tag_notes(old_notes, f"[BLOCKER:captcha] {reason}"))
                    stats["captcha"] += 1
                elif kind == "account_required":
                    _update_row(db_path, it["id"], "external_ats_review", _clean_tag_notes(old_notes, f"[BLOCKER:account_required] {reason}"))
                    stats["account_required"] += 1
            except Exception as e:
                stats["errors"] += 1
                print(f"  [{idx}/{len(items)}] ⚠️ Error auditando {it['company']} ({it['domain']}): {str(e)[:90]}", flush=True)

        await browser.close()

    print(f"📋 [AUDIT] Resumen {db_path.name}: {stats}", flush=True)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit external_ats_review rows for false positives.")
    ap.add_argument("--db", type=str, default=str(DEFAULT_DB))
    ap.add_argument("--limit", type=int, default=int(os.environ.get("AUDIT_LIMIT", "30")))
    args = ap.parse_args()
    asyncio.run(run_audit(Path(args.db), args.limit))


if __name__ == "__main__":
    main()
