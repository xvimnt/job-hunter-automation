#!/usr/bin/env python3
"""
Automated Batch Job Application Runner for Javier Monterroso
Workflow:
1. Logs into Welcome to the Jungle once via browser session.
2. For each high-priority job offer:
   - Navigates to the job page.
   - Clicks [data-testid='job_header-button-apply'] or [data-testid='job_sticky-button-apply'].
   - If redirected to internal /apply:
     * Fills text inputs (firstname, lastname, email, phone, linkedin, github, portfolio).
     * Uploads candidate CV (resume-upload).
     * Fills coverLetter textarea with custom zero-placeholder letter.
     * Checks consent box ([data-testid='apply-form-consent']).
     * Clicks [data-testid='apply-form-submit'] ("Envoyer ma candidature").
     * Marks as 'applied' in applications.db.
   - If redirects to external career ATS (e.g. Thales, Safran, Siemens):
     * Records direct ATS link in notes & flags 'external_ats_review'.
"""

import asyncio
import datetime
import os
import sqlite3
import sys
import time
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
    "subtitle": "AI Engineer & Senior Software Engineer (ECE Paris)",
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
        WHERE status IN ('cover_letter_ready', 'discovered')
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
    """Signs into WTTJ in the browser session."""
    print("[Auth] Logging into Welcome to the Jungle...")
    signin_url = "https://www.welcometothejungle.com/fr/authenticate/signin"
    await page.goto(signin_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    email_input = page.locator("input[type='email'], input[name='email'], input[name='session[email]']").first
    password_input = page.locator("input[type='password'], input[name='password'], input[name='session[password]']").first

    if await email_input.count() > 0 and await email_input.is_visible():
        await email_input.fill(EMAIL)
        await password_input.fill(PASSWORD)
        submit_btn = page.locator("button[type='submit']").first
        await submit_btn.click()
        await asyncio.sleep(5)
        print(f"[Auth] Logged in successfully. Current page: {page.url}")
    else:
        print("[Auth] Session already active or alternate form.")

async def apply_to_job(page, job):
    url = job["url"].rstrip("/")
    company = job["company"]
    title = job["title"]

    letter_path = Path(job["cover_letter_path"] or "")
    if not letter_path.is_absolute():
        letter_path = BASE_DIR / letter_path
    elif not letter_path.exists():
        letter_path = BASE_DIR / "cover_letters" / letter_path.name

    letter_text = letter_path.read_text() if letter_path.exists() else ""

    print(f"\n=======================================================")
    print(f"Target: [{job['match_score']}%] {company} - {title}")
    print(f"URL: {url}")
    print(f"=======================================================")

    try:
        # 1. Open the job listing
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(3.5)

        # 2. Click Postuler on the page
        apply_btn = page.locator("[data-testid='job_header-button-apply'], [data-testid='job_sticky-button-apply'], a:has-text('Postuler'), button:has-text('Postuler')").first
        if await apply_btn.count() == 0:
            print("[Apply] Could not find Postuler button on job page.")
            mark_application_status(job["id"], "apply_failed", "No apply button found")
            return False, "No apply button"

        target_attr = await apply_btn.get_attribute("target")
        href_attr = await apply_btn.get_attribute("href") or ""

        # Check if external redirect link directly on the button
        if href_attr.startswith("http") and "welcometothejungle.com" not in href_attr:
            print(f"[Apply] External career site redirect detected: {href_attr}")
            mark_application_status(job["id"], "external_ats_review", f"External ATS URL: {href_attr}")
            return False, "External ATS link"

        print("[Apply] Clicking Postuler button...")
        await apply_btn.click()
        await asyncio.sleep(4)

        # If it navigated to /apply or stayed on internal WTTJ
        print(f"[Apply] Form page URL: {page.url}")

        if "/apply" in page.url:
            # Native WTTJ Application Form
            # Fill inputs
            field_values = {
                "firstname": CANDIDATE["first_name"],
                "lastname": CANDIDATE["last_name"],
                "email": CANDIDATE["email"],
                "phone": CANDIDATE["phone_display"],
                "subtitle": CANDIDATE["subtitle"],
                "media.media_website": CANDIDATE["portfolio"],
                "media.media_linkedin": CANDIDATE["linkedin"],
                "media.media_github": CANDIDATE["github"],
            }
            for field, val in field_values.items():
                try:
                    loc = page.locator(f"input[name='{field}'], [data-testid='apply-form-field-{field}']").first
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(val)
                except Exception:
                    pass

            # Fill cover letter
            try:
                cl_box = page.locator("textarea[name='coverLetter'], textarea[name*='cover'], textarea").first
                if await cl_box.count() > 0 and await cl_box.is_visible():
                    await cl_box.fill(letter_text)
                    print("[Apply] Inserted tailored cover letter.")
            except Exception as e:
                print(f"[Apply] Cover letter note: {e}")

            # Upload CV
            if CV_PATH.exists():
                try:
                    file_input = page.locator("input[name='resume-upload'], input[type='file']").first
                    if await file_input.count() > 0:
                        await file_input.set_input_files(str(CV_PATH))
                        print(f"[Apply] Attached CV: {CV_PATH.name}")
                except Exception as e:
                    print(f"[Apply] CV note: {e}")

            # Accept consent checkbox if required
            try:
                consent = page.locator("[data-testid='apply-form-consent'], input[name='consent']").first
                if await consent.count() > 0 and not await consent.is_checked():
                    await consent.check()
            except Exception:
                pass

            await asyncio.sleep(2)

            # Submit application
            submit_btn = page.locator("[data-testid='apply-form-submit'], button:has-text('Envoyer ma candidature')").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                print("[Apply] Clicking [data-testid='apply-form-submit'] ('Envoyer ma candidature')...")
                await submit_btn.click()
                await asyncio.sleep(5)
                mark_application_status(job["id"], "applied", notes="Applied via Sunday batch automation")
                print(f"🎉 Successfully applied to {company}!")
                return True, "Applied"
            else:
                print("[Apply] Submit button not visible.")
                mark_application_status(job["id"], "apply_failed", notes="Submit button not visible")
                return False, "Submit not found"

        else:
            print(f"[Apply] Redirected outside WTTJ internal apply: {page.url}")
            mark_application_status(job["id"], "external_ats_review", notes=f"Redirected to: {page.url}")
            return False, "External ATS redirect"

    except Exception as e:
        print(f"❌ Error applying to {company}: {e}")
        mark_application_status(job["id"], "apply_failed", notes=str(e)[:100])
        return False, str(e)

async def run_batch():
    from job_applier import run_pipeline_async
    print("[Pipeline] Scanning latest weekly jobs and generating cover letters...")
    await run_pipeline_async()

    pending = get_pending_applications(limit=15, min_score=90)
    print(f"\n[Batch] Found {len(pending)} high-priority opportunities ready to process.")

    if not pending:
        print("[Batch] No pending applications ready.")
        return

    applied_count = 0
    external_count = 0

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

        # Sign in once
        await ensure_logged_in(page)

        for job in pending:
            ok, status_type = await apply_to_job(page, job)
            if ok:
                applied_count += 1
            elif status_type == "External ATS":
                external_count += 1
            await asyncio.sleep(4)

        await browser.close()

    print(f"\n=======================================================")
    print(f"📊 Batch Summary:")
    print(f"   - Directly Applied: {applied_count}")
    print(f"   - External ATS Tracked: {external_count}")
    print(f"   - Total Processed: {len(pending)}")
    print(f"=======================================================")

if __name__ == "__main__":
    asyncio.run(run_batch())
