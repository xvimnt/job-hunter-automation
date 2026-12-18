#!/usr/bin/env python3
"""
Browser Automation Script for Applying to Jobs (WTTJ, LinkedIn, Indeed)
Features:
- Launches Brave Browser (or Chromium) headed so you see the application being filled.
- Loads candidate profile (Javier Monterroso, Paris, France).
- Retrieves job details & pre-generated tailored cover letter.
- Navigates to application page, uploads CV, fills candidate fields, pastes cover letter.
- Waits for user visual inspection / confirmation before final submit, or submits directly.
- Updates applications.db automatically.
"""

import argparse
import asyncio
import os
import sqlite3
import sys
import time
from pathlib import Path
from playwright.async_api import async_playwright

BASE_DIR = Path.home() / ".local" / "share" / "job-hunter-agent"
DB_PATH = BASE_DIR / "applications.db"
CV_PATH = BASE_DIR / "Javier_Monterroso_CV_2027.pdf"

BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
WTTJ_ENV_FILE = Path.home() / ".local" / "share" / "mcp-servers" / "wttj-mcp" / ".env"

CANDIDATE = {
    "first_name": "Javier",
    "last_name": "Monterroso",
    "full_name": "Javier Monterroso",
    "email": "jvmonteros98@gmail.com",
    "phone": "+33753425809",
    "phone_display": "+33 7 53 42 58 09",
    "city": "Paris",
    "location": "Paris, France",
    "linkedin": "https://linkedin.com/in/xvimnt",
    "github": "https://github.com/xvimnt",
    "portfolio": "https://xvimnt.ai.studio"
}

def get_job_by_company(company_keyword):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM applications 
        WHERE company LIKE ? AND status = 'cover_letter_ready'
        ORDER BY match_score DESC LIMIT 1
    """, (f"%{company_keyword}%",))
    return cur.fetchone()

def mark_applied(job_id, notes="Applied via browser automation"):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        UPDATE applications 
        SET status = 'applied', applied_at = CURRENT_TIMESTAMP, notes = ?
        WHERE id = ?
    """, (notes, job_id))
    conn.commit()

async def fill_wttj_form(page, job, cover_letter_text, dry_run=True):
    print(f"\n[Browser] Navigating to {job['url']}...")
    await page.goto(job['url'], wait_until="domcontentloaded")
    await asyncio.sleep(2)

    # Click on Postuler / Apply button
    apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler'), a:has-text('Apply'), button:has-text('Apply')").first
    if await apply_btn.count() > 0:
        print("[Browser] Found Apply button, clicking...")
        # Check if it opens a new page or a drawer
        await apply_btn.click()
        await asyncio.sleep(2)

    # Try common input fields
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
                print(f"[Browser] Filled {name_attr} -> {value}")
        except Exception:
            pass

    # Cover letter textarea
    try:
        cl_box = page.locator("textarea[name*='cover'], textarea[id*='cover'], textarea[placeholder*='lettre'], textarea[placeholder*='message'], textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cover_letter_text)
            print("[Browser] Filled cover letter in textarea.")
    except Exception as e:
        print(f"[Browser] Note on cover letter box: {e}")

    # Resume upload
    if CV_PATH.exists():
        try:
            file_input = page.locator("input[type='file']").first
            if await file_input.count() > 0:
                await file_input.set_input_files(str(CV_PATH))
                print(f"[Browser] Uploaded CV: {CV_PATH}")
        except Exception as e:
            print(f"[Browser] Note on file upload: {e}")

    print("\n[Browser] ✨ Form pre-filled successfully!")
    if dry_run:
        print("[Browser] DRY-RUN MODE: Browser will remain open for your inspection.")
        print("[Browser] Review the fields and click submit when ready, or press Enter here to exit.")
        input("Press Enter in this terminal once you are done reviewing...")
    else:
        print("[Browser] Auto-submitting...")
        submit_btn = page.locator("button[type='submit'], input[type='submit'], button:has-text('Envoyer'), button:has-text('Submit')").first
        if await submit_btn.count() > 0:
            await submit_btn.click()
            await asyncio.sleep(3)
            mark_applied(job["id"], "Auto-submitted via automation script")
            print("[Browser] Application submitted and marked as 'applied' in DB!")

async def run(company_name, dry_run=True):
    job = get_job_by_company(company_name)
    if not job:
        print(f"No pending application found for company matching '{company_name}'.")
        print("Run dashboard.py to see available jobs.")
        return

    cover_letter_path = Path(job["cover_letter_path"])
    cover_letter_text = cover_letter_path.read_text() if cover_letter_path.exists() else ""

    print(f"=== Starting Application Automation ===")
    print(f"Company:  {job['company']}")
    print(f"Role:     {job['title']}")
    print(f"Contract: {job['contract']}")
    print(f"URL:      {job['url']}")
    print(f"Letter:   {cover_letter_path}")
    print(f"CV:       {CV_PATH}")

    async with async_playwright() as p:
        browser_exec = BRAVE_PATH if os.path.exists(BRAVE_PATH) else None
        browser = await p.chromium.launch(
            executable_path=browser_exec,
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"]
        )
        context = await browser.new_context(viewport=None)

        # Inject authenticated WTTJ session cookie if available
        if WTTJ_ENV_FILE.exists():
            for line in WTTJ_ENV_FILE.read_text().splitlines():
                if line.startswith("WTTJ_SESSION_KEY="):
                    skey = line.split("=", 1)[1].strip()
                    if skey:
                        await context.add_cookies([{
                            "name": "wttj_api_session_key",
                            "value": skey,
                            "domain": ".welcometothejungle.com",
                            "path": "/",
                            "secure": True,
                            "httpOnly": True,
                        }])
                        print("[Browser] Injected authenticated WTTJ session cookie.")
                    break

        page = await context.new_page()

        await fill_wttj_form(page, job, cover_letter_text, dry_run=dry_run)
        await browser.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto apply to job via browser automation")
    parser.add_argument("company", nargs="?", default="Silae", help="Company name (e.g., Silae, Thales, Wavestone)")
    parser.add_argument("--submit", action="store_true", help="Automatically submit without waiting for manual confirmation")
    args = parser.parse_args()

    asyncio.run(run(args.company, dry_run=not args.submit))
