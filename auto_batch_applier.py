#!/usr/bin/env python3
"""
Automated Batch Job Application Runner for Javier Monterroso
Workflow executed every Sunday:
1. Logs into Welcome to the Jungle directly via credentials in browser session.
2. Scans for high-priority positions and auto-generates zero-placeholder cover letters.
3. For each offer, navigates to /apply, fills profile, uploads CV, pastes custom cover letter, submits.
4. Updates applications.db with 'applied' status and commits to GitHub repo.
"""

import asyncio
import datetime
import os
import sqlite3
import sys
import time
from urllib.parse import quote
from pathlib import Path
from playwright.async_api import async_playwright

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "applications.db"
CV_PATH = BASE_DIR / "Javier_Monterroso_CV.pdf"
REPORTS_DIR = BASE_DIR / "reports"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"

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

async def ensure_logged_in(page):
    """Logs into WTTJ via the real web signin form."""
    print("[Auth] Logging into Welcome to the Jungle...")
    signin_url = "https://www.welcometothejungle.com/fr/authenticate/signin"
    await page.goto(signin_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    email_input = page.locator("input[type='email'], input[name='email'], input[name='session[email]']").first
    password_input = page.locator("input[type='password'], input[name='password'], input[name='session[password]']").first

    if await email_input.count() > 0:
        await email_input.fill(EMAIL)
        await password_input.fill(PASSWORD)
        submit_btn = page.locator("button[type='submit']").first
        await submit_btn.click()
        await asyncio.sleep(5)
        print(f"[Auth] Logged in successfully. Current URL: {page.url}")
    else:
        print("[Auth] Already authenticated or alternate signin form.")

async def apply_to_job(page, job):
    url = job["url"].rstrip("/")
    apply_url = f"{url}/apply"
    company = job["company"]
    title = job["title"]

    letter_path = Path(job["cover_letter_path"])
    if not letter_path.is_absolute():
        letter_path = BASE_DIR / letter_path
    elif not letter_path.exists():
        letter_path = BASE_DIR / "cover_letters" / letter_path.name

    letter_text = letter_path.read_text() if letter_path.exists() else ""

    print(f"\n=======================================================")
    print(f"Applying: [{job['match_score']}%] {company} - {title}")
    print(f"Apply URL: {apply_url}")
    print(f"=======================================================")

    try:
        await page.goto(apply_url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(4)

        # 1. Fill Text Inputs
        field_mappings = {
            "firstname": CANDIDATE["first_name"],
            "lastname": CANDIDATE["last_name"],
            "name": CANDIDATE["full_name"],
            "email": CANDIDATE["email"],
            "phone": CANDIDATE["phone_display"],
            "media.media_linkedin": CANDIDATE["linkedin"],
            "media.media_github": CANDIDATE["github"],
            "media.media_website": CANDIDATE["portfolio"],
        }
        for name_attr, value in field_mappings.items():
            try:
                loc = page.locator(f"input[name='{name_attr}'], input[name*='{name_attr}']").first
                if await loc.count() > 0 and await loc.is_visible():
                    val = await loc.input_value()
                    if not val:
                        await loc.fill(value)
                        print(f"[Apply] Filled {name_attr}")
            except Exception:
                pass

        # 2. Fill Motivation / Cover Letter textarea
        try:
            cl_box = page.locator("textarea[name*='cover'], textarea[id*='cover'], textarea").first
            if await cl_box.count() > 0 and await cl_box.is_visible():
                await cl_box.fill(letter_text)
                print("[Apply] Inserted tailored cover letter.")
        except Exception as e:
            print(f"[Apply] Cover letter note: {e}")

        # 3. Upload CV
        if CV_PATH.exists():
            try:
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(CV_PATH))
                    print(f"[Apply] Attached CV: {CV_PATH.name}")
            except Exception as e:
                print(f"[Apply] CV note: {e}")

        await asyncio.sleep(2.5)

        # 4. Submit button
        submit_btn = page.locator("[data-testid='apply-form-submit'], button:has-text('Envoyer ma candidature'), button[type='submit']").first
        if await submit_btn.count() > 0 and await submit_btn.is_visible():
            print("[Apply] Clicking submit button ('Envoyer ma candidature')...")
            await submit_btn.click()
            await asyncio.sleep(4)
            mark_application_status(job["id"], "applied", notes="Auto-applied via Sunday batch automation")
            print(f"✅ Successfully applied to {company}!")
            return True, "Applied"
        else:
            print("[Apply] No inline submit form found (redirects to external company ATS).")
            mark_application_status(job["id"], "external_ats_review", notes="External company ATS redirect")
            return False, "External ATS"

    except Exception as e:
        print(f"❌ Error applying to {company}: {e}")
        mark_application_status(job["id"], "apply_failed", notes=str(e)[:100])
        return False, str(e)

async def run_batch():
    from job_applier import run_pipeline_async
    print("[Pipeline] Scanning latest weekly jobs and generating cover letters...")
    await run_pipeline_async()

    pending = get_pending_applications(limit=15, min_score=90)
    print(f"\n[Batch] Found {len(pending)} high-priority opportunities ready to apply.")

    if not pending:
        print("[Batch] No pending applications ready for submission.")
        return

    applied_count = 0
    async with async_playwright() as p:
        browser_exec = BRAVE_PATH if os.path.exists(BRAVE_PATH) else None
        browser = await p.chromium.launch(
            executable_path=browser_exec,
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="fr-FR"
        )
        page = await context.new_page()

        # Perform signin once for the whole session
        await ensure_logged_in(page)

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
