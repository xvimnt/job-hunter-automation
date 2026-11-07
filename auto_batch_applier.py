#!/usr/bin/env python3
"""
Automated Batch Job Application Runner for Javier Monterroso
Workflow executed every Sunday:
1. Refreshes WTTJ authenticated session token.
2. Scans for all unapplied positions with generated cover letters (status = 'cover_letter_ready').
3. Sequentially launches browser, fills form, uploads CV, pastes custom cover letter, submits.
4. Updates applications.db with 'applied' status and timestamp.
5. Emits a weekly execution report.
"""

import asyncio
import datetime
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from playwright.async_api import async_playwright

BASE_DIR = Path.home() / ".local" / "share" / "job-hunter-agent"
if not BASE_DIR.exists():
    BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "applications.db"
CV_PATH = BASE_DIR / "Javier_Monterroso_CV.pdf"
REPORTS_DIR = BASE_DIR / "reports"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"

WTTJ_DIR = Path.home() / ".local" / "share" / "mcp-servers" / "wttj-mcp"
WTTJ_ENV_FILE = WTTJ_DIR / ".env"
WTTJ_PYTHON = WTTJ_DIR / ".venv" / "bin" / "python"

# Support env vars for GitHub Actions or fallback
EMAIL = os.getenv("WTTJ_EMAIL", "jvmonteros98@gmail.com")
PASSWORD = os.getenv("WTTJ_PASSWORD", "2t7y*1fi3VWPMz")

CANDIDATE = {
    "first_name": "Javier",
    "last_name": "Monterroso",
    "full_name": "Javier Monterroso",
    "email": EMAIL,
    "phone": "+33753425809",
    "phone_display": "+33 7 53 42 58 09",
    "city": "Paris",
    "location": "Paris, France",
    "linkedin": "https://linkedin.com/in/xvimnt",
    "github": "https://github.com/xvimnt",
    "portfolio": "https://xvimnt.ai.studio"
}

def refresh_wttj_session():
    """Runs refresh_token.py or authenticates directly."""
    script = WTTJ_DIR / "scripts" / "refresh_token.py"
    if script.exists() and WTTJ_PYTHON.exists():
        print("[Auth] Refreshing WTTJ session token via local script...")
        try:
            res = subprocess.run([str(WTTJ_PYTHON), str(script)], capture_output=True, text=True, timeout=60)
            print("[Auth]", res.stdout.strip() or res.stderr.strip())
        except Exception as e:
            print(f"[Auth Error]: {e}")

def get_pending_applications(limit=15, min_score=90):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM applications 
        WHERE status = 'cover_letter_ready' 
          AND match_score >= ?
        ORDER BY match_score DESC, created_at DESC
        LIMIT ?
    """, (min_score, limit))
    return cur.fetchall()

def mark_application_status(job_id, status, notes=""):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        UPDATE applications 
        SET status = ?, applied_at = CURRENT_TIMESTAMP, notes = ?
        WHERE id = ?
    """, (status, notes, job_id))
    conn.commit()

async def apply_to_job(page, job):
    url = job["url"]
    company = job["company"]
    title = job["title"]
    letter_path = Path(job["cover_letter_path"])
    if not letter_path.is_absolute():
        letter_path = BASE_DIR / letter_path
    elif not letter_path.exists():
        # Fallback to local cover_letters dir
        letter_path = BASE_DIR / "cover_letters" / letter_path.name

    letter_text = letter_path.read_text() if letter_path.exists() else ""

    print(f"\n=======================================================")
    print(f"Applying: [{job['match_score']}%] {company} - {title}")
    print(f"URL: {url}")
    print(f"=======================================================")

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2.5)

        # 1. Click Postuler / Apply
        apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler'), a:has-text('Apply'), button:has-text('Apply')").first
        if await apply_btn.count() > 0:
            print("[Apply] Found Apply button, clicking...")
            await apply_btn.click()
            await asyncio.sleep(2.5)

        # 2. Fill text inputs
        inputs = {
            "firstname": CANDIDATE["first_name"],
            "lastname": CANDIDATE["last_name"],
            "name": CANDIDATE["full_name"],
            "email": CANDIDATE["email"],
            "phone": CANDIDATE["phone_display"],
            "linkedin": CANDIDATE["linkedin"],
            "github": CANDIDATE["github"],
            "website": CANDIDATE["portfolio"],
        }
        for name_attr, value in inputs.items():
            try:
                selector = f"input[name*='{name_attr}'], input[id*='{name_attr}'], input[autocomplete*='{name_attr}']"
                loc = page.locator(selector).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(value)
            except Exception:
                pass

        # 3. Fill Cover Letter
        try:
            cl_box = page.locator("textarea[name*='cover'], textarea[id*='cover'], textarea[placeholder*='lettre'], textarea[placeholder*='message'], textarea").first
            if await cl_box.count() > 0 and await cl_box.is_visible():
                await cl_box.fill(letter_text)
                print("[Apply] Inserted tailored cover letter.")
        except Exception as e:
            print(f"[Apply] Cover letter note: {e}")

        # 4. Upload CV
        if CV_PATH.exists():
            try:
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(CV_PATH))
                    print(f"[Apply] Attached CV: {CV_PATH.name}")
            except Exception as e:
                print(f"[Apply] CV upload note: {e}")

        await asyncio.sleep(2)

        # 5. Submit
        submit_btn = page.locator("button[type='submit'], input[type='submit'], button:has-text('Envoyer'), button:has-text('Confirmer')").first
        if await submit_btn.count() > 0 and await submit_btn.is_visible():
            print("[Apply] Submitting application...")
            await submit_btn.click()
            await asyncio.sleep(4)
            mark_application_status(job["id"], "applied", notes="Auto-applied via Sunday batch automation")
            print(f"✅ Successfully applied to {company}!")
            return True, "Applied"
        else:
            print("[Apply] No direct inline submit button found (might redirect to external ATS).")
            mark_application_status(job["id"], "external_ats_review", notes="Requires manual click on external ATS")
            return False, "External ATS redirect"

    except Exception as e:
        print(f"❌ Error applying to {company}: {e}")
        mark_application_status(job["id"], "apply_failed", notes=str(e)[:100])
        return False, str(e)

async def run_batch():
    # 1. Update pipeline first
    from job_applier import run_pipeline_async
    print("[Pipeline] Scanning latest weekly jobs and generating cover letters...")
    await run_pipeline_async()

    # 2. Refresh credentials if locally available
    refresh_wttj_session()

    # 3. Fetch ready jobs
    pending = get_pending_applications(limit=15, min_score=90)
    print(f"\n[Batch] Found {len(pending)} high-priority opportunities ready to apply.")

    if not pending:
        print("[Batch] No pending applications ready for submission.")
        return

    # Extract session cookie if present
    skey = ""
    if WTTJ_ENV_FILE.exists():
        for line in WTTJ_ENV_FILE.read_text().splitlines():
            if line.startswith("WTTJ_SESSION_KEY="):
                skey = line.split("=", 1)[1].strip()
                break

    applied_count = 0
    async with async_playwright() as p:
        browser_exec = BRAVE_PATH if os.path.exists(BRAVE_PATH) else None
        browser = await p.chromium.launch(
            executable_path=browser_exec,
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context()
        if skey:
            await context.add_cookies([{
                "name": "wttj_api_session_key",
                "value": skey,
                "domain": ".welcometothejungle.com",
                "path": "/",
                "secure": True,
                "httpOnly": True,
            }])

        page = await context.new_page()

        for job in pending:
            ok, msg = await apply_to_job(page, job)
            if ok:
                applied_count += 1
            await asyncio.sleep(4)

        await browser.close()

    print(f"\n=======================================================")
    print(f"🎉 Batch Finished: Applied to {applied_count}/{len(pending)} jobs.")
    print(f"=======================================================")

if __name__ == "__main__":
    asyncio.run(run_batch())
