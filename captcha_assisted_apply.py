#!/usr/bin/env python3
"""
Human-in-the-loop Assisted Apply Runner for CAPTCHA-gated ATS forms (Ashby, Lever, Greenhouse).

- Opens 1 single visible browser window (headless=False, never calls bring_to_front()).
- Automatically fills every field, uploads the matching track CV (CDI vs Stage), and selects dropdowns/radios/checkboxes.
- NEVER touches, clicks, solves, or bypasses any CAPTCHA/reCAPTCHA/hCaptcha/Turnstile challenge.
- Notifies the user via macOS notification when the form is filled and ready for human CAPTCHA completion + submit.
- Polls passively for official confirmation text/URL; marks `status='applied'` in the right SQLite DB and advances to the next offer!

Usage:
  python captcha_assisted_apply.py [--limit 10] [--start-index 0] [--track all|cdi|stage]
"""

import argparse
import asyncio
import json
import sqlite3
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List

from playwright.async_api import async_playwright

BASE_DIR = Path(__file__).resolve().parent
PROFILE = json.loads((BASE_DIR / "candidate_profile.json").read_text(encoding="utf-8"))

SUCCESS_MARKERS = (
    "application submitted",
    "successfully submitted",
    "your application was successfully submitted",
    "your application was already submitted",
    "already submitted",
    "carefully review your application",
    "we'll carefully review",
    "we received your previous application",
    "your application has been submitted",
    "your application has been received",
    "we have received your application",
    "we've received your application",
    "thank you for applying",
    "thanks for applying",
    "merci pour votre candidature",
    "candidature envoyée",
    "votre candidature a bien été",
    "votre candidature a été envoyée",
    "envoyée avec succès",
    "c'est fait !",
    "nous avons bien reçu",
    "/thanks",
    "confirmation",
)


def notify(title: str, message: str) -> None:
    try:
        subprocess.run(
            ["osascript", "-e", f'display notification "{message}" with title "{title}"'],
            check=False,
            timeout=5,
        )
    except Exception:
        pass


def load_queue(track_filter: str = "all") -> List[Dict[str, Any]]:
    sources = []
    if track_filter in ("all", "cdi"):
        sources.append(("CDI", BASE_DIR / "applications.db", BASE_DIR / "Javier_Monterroso_CV_2027.pdf"))
    if track_filter in ("all", "stage"):
        sources.append(("STAGE", BASE_DIR / "stage_applications.db", BASE_DIR / "Javier_Monterroso_CV_Stage.pdf"))

    seen_urls = set()
    queue: List[Dict[str, Any]] = []
    for track, db_path, cv_path in sources:
        if not db_path.exists():
            continue
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, company, title, match_score, url, notes, cover_letter_path "
            "FROM applications WHERE status='external_ats_review' AND lower(notes) LIKE '%[blocker:captcha]%' "
            "ORDER BY match_score DESC"
        ).fetchall()
        conn.close()
        for r in rows:
            notes = r["notes"] or ""
            target = r["url"] or ""
            if "External ATS: " in notes:
                target = notes.split("External ATS: ")[1].split(" |")[0].split("[BLOCKER:")[0].split("[AUDIT:")[0].split("\n")[0].strip()
            dom = urllib.parse.urlparse(target).netloc.lower()
            if not any(k in dom for k in ("ashbyhq.com", "lever.co", "greenhouse.io", "grnh.se")):
                continue
            dedup_key = target.split("?")[0].rstrip("/")
            if dedup_key in seen_urls:
                continue
            seen_urls.add(dedup_key)
            queue.append({
                "id": r["id"],
                "track": track,
                "db_path": db_path,
                "cv_path": cv_path,
                "company": r["company"],
                "title": r["title"],
                "score": r["match_score"] or 0,
                "domain": dom,
                "target_url": target,
                "cover_letter_path": r["cover_letter_path"] or "",
            })

    queue.sort(key=lambda x: -x["score"])
    return queue


async def fill_without_submit(page, item: Dict[str, Any], cover_letter_text: str) -> None:
    """Fills Ashby/Lever/Greenhouse form cleanly using existing handler logic, stopping before CAPTCHA."""
    from ats_handlers.modern_ats import AshbyHandler, GreenhouseHandler, LeverHandler

    dom = item["domain"]
    cv_path = item["cv_path"]
    url = item["target_url"]
    if "ashbyhq.com" in dom:
        parsed = urllib.parse.urlsplit(url)
        if "/application" not in parsed.path:
            url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/") + "/application", parsed.query, ""))
        handler = AshbyHandler(PROFILE, cv_path)
    elif "lever.co" in dom:
        if "/apply" not in url:
            base, *qs = url.split("?", 1)
            url = base.rstrip("/") + "/apply" + ("?" + qs[0] if qs else "")
        handler = LeverHandler(PROFILE, cv_path)
    else:
        handler = GreenhouseHandler(PROFILE, cv_path)

    print(f"  Filling form via {handler.ats_name} (CV={cv_path.name}) -> {url}", flush=True)
    # Run the handler's fill + click; it NEVER bypasses CAPTCHAs and returns cleanly when CAPTCHA appears
    ok, msg = await handler.apply(
        page,
        {"id": item["id"], "company": item["company"], "title": item["title"], "url": url, "apply_url": url},
        cover_letter_text,
    )
    if ok:
        print(f"  [AUTO-CONFIRMED] {msg}", flush=True)
        mark_applied(item, f"Applied via assisted runner ({handler.ats_name}): {msg}")
        return True
    print(f"  [READY FOR USER] {msg}", flush=True)
    return False


def mark_applied(item: Dict[str, Any], note: str) -> None:
    conn = sqlite3.connect(item["db_path"])
    conn.execute(
        "UPDATE applications SET status='applied', applied_at=datetime('now'), notes=? WHERE id=?",
        (note[:240], item["id"]),
    )
    conn.commit()
    conn.close()
    print(f"  ✅ [DB SAVED] {item['company']} — {item['title']} -> APPLIED ({item['db_path'].name})", flush=True)


async def wait_for_user_confirmation(page, item: Dict[str, Any], max_wait: int = 360) -> bool:
    """Passively polls the visible page until the user solves the CAPTCHA & submits (or moves on)."""
    notify("Job Hunter — CAPTCHA listo", f"{item['company']} ({item['track']} {item['score']}%) rellenado. Resuelve el CAPTCHA y envía.")
    print(f"\n  🧑 [WAITING FOR YOU] Resuelve el CAPTCHA y envía '{item['company']}' (timeout {max_wait}s)...", flush=True)
    elapsed = 0
    while elapsed < max_wait:
        await asyncio.sleep(2.5)
        elapsed += 2.5
        try:
            u_low = (page.url or "").lower()
            txt = (await page.locator("body").inner_text()).lower()
            if any(m in u_low or m in txt for m in SUCCESS_MARKERS):
                mark_applied(item, f"Applied with user CAPTCHA completion on {item['target_url']}")
                notify("Candidatura confirmada ✅", f"{item['company']} marcada como APPLIED")
                await asyncio.sleep(1.5)
                return True
        except Exception:
            break
    print(f"  ⏭️ [TIMEOUT/SKIP] Sin confirmación para {item['company']} tras {max_wait}s; queda pendiente.", flush=True)
    return False


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--start-index", type=int, default=0)
    ap.add_argument("--track", choices=["all", "cdi", "stage"], default="all")
    ap.add_argument("--wait-seconds", type=int, default=360)
    ap.add_argument("--cdp-url", type=str, default="", help="Attach to an already-running isolated Brave via CDP (e.g. http://127.0.0.1:9222)")
    args = ap.parse_args()

    queue = load_queue(args.track)
    batch = queue[args.start_index : args.start_index + args.limit]
    print(f"=== Assisted CAPTCHA Apply Queue: {len(batch)} of {len(queue)} offers (track={args.track}) ===", flush=True)
    if not batch:
        print("No matching offers found.", flush=True)
        return

    applied_count = 0
    from wttj_form_autofill import get_browser
    browser_exe = get_browser()
    async with async_playwright() as p:
        attached = bool(args.cdp_url)
        if attached:
            browser = await p.chromium.connect_over_cdp(args.cdp_url)
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context(viewport={"width": 1280, "height": 900}, locale="fr-FR")
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            print(f"Connected to isolated Brave via CDP: {args.cdp_url} (reusing single tab)", flush=True)
        else:
            browser = await p.chromium.launch(
                executable_path=browser_exe,
                headless=False,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-gpu"],
            )
            ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, locale="fr-FR")
            page = await ctx.new_page()

        for idx, item in enumerate(batch, 1):
            print(f"\n[{idx}/{len(batch)}] ({item['track']} {item['score']}%) {item['company']} — {item['title']}", flush=True)
            cl_text = ""
            cl_p = item["cover_letter_path"]
            if cl_p and Path(cl_p).exists():
                cl_text = Path(cl_p).read_text(encoding="utf-8", errors="ignore")
            elif cl_p and (BASE_DIR / cl_p).exists():
                cl_text = (BASE_DIR / cl_p).read_text(encoding="utf-8", errors="ignore")

            auto_done = await fill_without_submit(page, item, cl_text)
            if auto_done:
                applied_count += 1
                continue
            confirmed = await wait_for_user_confirmation(page, item, max_wait=args.wait_seconds)
            if confirmed:
                applied_count += 1

        if not attached:
            await browser.close()

    print(f"\n=== Assisted Batch Complete: {applied_count}/{len(batch)} confirmed APPLIED ===", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
