#!/usr/bin/env python3
"""
Automated Batch Job Application Runner for Javier Monterroso
Architecture:
1. Executes daily/weekly discovery pipeline:
   - Scans WTTJ/Algolia for top matching English CDI Full-Stack & AI roles (>=85% score, no stages/internships).
   - Generates zero-placeholder, tailored EN cover letters into cover_letters/.
2. Dynamic Hybrid Application Flow:
   - For every high-priority opportunity, queries the WTTJ job details API to determine:
     * ATS Type: 'wkit' (native WTTJ), 'kombo', or 'external' (Workday, Taleo, SmartRecruiters, etc.)
     * Direct Apply URL: `apply_url` or direct `/apply` portal.
   - External ATS System (Modular & Recorded):
     * Resolves the domain using `ATSRegistry`.
     * If a domain handler exists (e.g. `phenom_workday.py`, `teamtailor.py`, `smartrecruiters.py`):
       - Executes automated form completion, CV upload, and letter injection.
       - Records the domain, script path, and success count in the `ats_automations` SQLite table.
       - Marks the job as `applied` or `external_ats_review`.
     * If a new domain is discovered:
       - Automatically records the domain into `ats_automations` as pending/template for future runs.
       - Stores direct ATS application link with tailored cover letter in `applications.db`.
   - Native WTTJ jobs ('wkit'):
     * Uses Playwright with authenticated session cookie and stealth settings to open `/apply`.
     * Fills candidate credentials (first/last name, email, phone, bio, portfolio, LinkedIn, GitHub).
     * Uploads candidate PDF CV (`Javier_Monterroso_CV_2027.pdf`).
     * Attaches tailored cover letter.
     * Answers required ATS screening questions.
     * Confirms GDPR consent and submits ("Envoyer ma candidature").
     * Updates database status to 'applied'.
3. Generates weekly markdown digest report with direct application links, ATS script records, and attached letters.
"""

import asyncio
import datetime
import json
import os
import sqlite3
import sys
import time
import urllib.request
from urllib.parse import urlparse
from pathlib import Path
from playwright.async_api import async_playwright

from ats_handlers.registry import ATSRegistry

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "applications.db"
CV_PATH = BASE_DIR / "Javier_Monterroso_CV_2027.pdf"
REPORTS_DIR = BASE_DIR / "reports"

EMAIL = os.getenv("WTTJ_EMAIL", "jvmonteros98@gmail.com")
PASSWORD = os.getenv("WTTJ_PASSWORD", "2t7y*1fi3VWPMz")
SESSION_KEY = os.getenv(
    "WTTJ_SESSION_KEY",
    "SFMyNTY.g3QAAAACbQAAAAtfY3NyZl90b2tlbm0AAAAYN0VFWGJaRUI2VlJQcHJOQ0xkWUFTT0ZObQAAABZndWFyZGlhbl9kZWZhdWx0X3Rva2VubQAAAVRleUpoYkdjaU9pSklVelV4TWlJc0luUjVjQ0k2SWtwWFZDSjkuZXlKaGRXUWlPaUozZEhScUxXRndhU0lzSW1WNGNDSTZNVGM1TmpZMU9UWTJPU3dpYVdGMElqb3hOemswTURZM05qWTVMQ0pwYzNNaU9pSjNkSFJxTFdGd2FTSXNJbXAwYVNJNkltTXhPR1JsTkdZMUxURXhZbVF0TkdJNFl5MDVaamxpTFRjMU56UTJNbUZoT0dWaU15SXNJbTVpWmlJNk1UYzVOREEyTnpZMk9Dd2ljM1ZpSWpvaU16RXhNalUwTmlJc0luUjVjQ0k2SW1GalkyVnpjeUo5LnVfNE95SE1IckJ4R0w0YXBfYzBtSGVUZkxhLU1lM1QzZl8wT196V1BrbzI4ai03eE0yZHZJOGlyYzZvNWVobXpyN0FhYkNNOE5xNXBLdGZHSW90Z29R.7M3ipPaWqyMQ6BFD669JuxRmzMDyiX0WGUjQVqaNmJU"
)

CANDIDATE = {
    "first_name": "Javier",
    "last_name": "Monterroso",
    "full_name": "Javier Monterroso",
    "email": EMAIL,
    "phone": "+33753425809",
    "phone_display": "+33 7 53 42 58 09",
    "subtitle": "Senior Full-Stack & AI Engineer · LLM Systems · UI/UX",
    "city": "Paris",
    "location": "Paris, France",
    "linkedin": "https://linkedin.com/in/xvimnt",
    "github": "https://github.com/xvimnt",
    "portfolio": "https://xvimnt.ai.studio"
}

ats_registry = ATSRegistry(DB_PATH, CANDIDATE, CV_PATH)

def get_pending_applications(limit=25, min_score=90):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM applications 
        WHERE status IN ('cover_letter_ready', 'discovered', 'apply_failed', 'external_ats_review')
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

def fetch_job_api_metadata(wttj_url):
    """Fetches real-time ATS metadata and apply link directly from WTTJ API."""
    if "/companies/" not in wttj_url or "/jobs/" not in wttj_url:
        return None
    try:
        parts = wttj_url.split("/companies/")[1].split("/jobs/")
        org_slug = parts[0]
        job_slug = parts[1].split("?")[0]
        api_url = f"https://api.welcometothejungle.com/api/v1/organizations/{org_slug}/jobs/{job_slug}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode())
            job = data.get("job", {})
            return {
                "ats": job.get("ats", "unknown"),
                "apply_url": job.get("apply_url"),
                "wttj_reference": job.get("wttj_reference"),
                "org_slug": org_slug,
                "job_slug": job_slug,
                "title": job.get("name")
            }
    except Exception as e:
        print(f"[API] Error fetching metadata for {wttj_url}: {e}")
        return None

def load_cover_letter(cover_letter_path: str) -> str:
    if not cover_letter_path:
        return ""
    p = Path(cover_letter_path)
    if not p.is_absolute():
        p = BASE_DIR / p
    elif not p.exists():
        p = BASE_DIR / "cover_letters" / p.name
    return p.read_text(encoding="utf-8") if p.exists() else ""

async def apply_wkit_native(page, job, meta):
    """Fills and submits a native WTTJ application via browser."""
    org_slug = meta["org_slug"]
    job_slug = meta["job_slug"]
    apply_url = f"https://www.welcometothejungle.com/fr/companies/{org_slug}/jobs/{job_slug}/apply"
    letter_text = load_cover_letter(job["cover_letter_path"])

    print(f"[Native Apply] Navigating to: {apply_url}")
    try:
        resp = await page.goto(apply_url, wait_until="networkidle", timeout=35000)
    except Exception:
        resp = await page.goto(apply_url, wait_until="domcontentloaded", timeout=35000)
        await asyncio.sleep(4)

    # Dismiss any cookie consent overlay
    try:
        cookie_btn = page.locator("#axeptio_btn_acceptAll, button:has-text('Accepter')").first
        if await cookie_btn.count() > 0 and await cookie_btn.is_visible():
            await cookie_btn.click()
    except Exception:
        pass

    # Check if form inputs loaded
    firstname_input = page.locator("input[name='firstname'], [data-testid='apply-form-field-firstname']").first
    if await firstname_input.count() == 0:
        print(f"[Native Apply] Form fields not ready (CloudFront WAF or 429 response: {resp.status if resp else 'None'}).")
        mark_application_status(
            job["id"], 
            "cover_letter_ready", 
            f"WTTJ Native Apply form protected by CloudFront WAF. Direct link: {apply_url}"
        )
        return False, "WAF Protected"

    # Fill basic candidate fields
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
            if await loc.count() > 0:
                current_val = await loc.input_value()
                if not current_val:
                    await loc.fill(val)
        except Exception:
            pass

    # Upload CV
    if CV_PATH.exists():
        try:
            file_input = page.locator("input[name='resume-upload'], input[type='file']").first
            if await file_input.count() > 0:
                await file_input.set_input_files(str(CV_PATH))
                print(f"[Native Apply] Attached CV: {CV_PATH.name}")
        except Exception as e:
            print(f"[Native Apply] CV note: {e}")

    # Fill cover letter
    if letter_text:
        try:
            cl_box = page.locator("textarea[name='coverLetter'], textarea[name*='cover']").first
            if await cl_box.count() > 0:
                await cl_box.fill(letter_text)
                print("[Native Apply] Attached tailored cover letter.")
        except Exception as e:
            print(f"[Native Apply] Cover letter note: {e}")

    # Fill ATS screening questions if any exist
    q_tas = await page.locator("textarea[name^='questions.']").all()
    if q_tas:
        q_answer = (
            "Senior Full-Stack & AI Engineer with 6+ years of production experience (Python, FastAPI, Django, Node.js, NestJS, "
            "TypeScript, React, Next.js, UI/UX) and 1+ year shipping LLM systems (conversational agents, LangChain, structured JSON pipelines). "
            "Fluent in EN/FR/ES, based in Paris. Available part-time/contract immediately and full-time (CDI) from April 2027."
        )
        for ta in q_tas:
            try:
                await ta.fill(q_answer)
            except Exception:
                pass

    # Consent checkbox
    try:
        consent = page.locator("[data-testid='apply-form-consent'], input[name='consent']").first
        if await consent.count() > 0 and not await consent.is_checked():
            await consent.check()
    except Exception:
        pass

    await asyncio.sleep(2)

    # Submit application
    submit_btn = page.locator("[data-testid='apply-form-submit'], button:has-text('Envoyer ma candidature')").first
    if await submit_btn.count() > 0:
        is_disabled = await submit_btn.is_disabled()
        if not is_disabled:
            print("[Native Apply] Submitting application...")
            await submit_btn.click()
            await asyncio.sleep(4)
            mark_application_status(job["id"], "applied", notes=f"Applied via WTTJ Native Portal on {datetime.date.today()}")
            print(f"🎉 Successfully applied to {job['company']}!")
            return True, "Applied"

    mark_application_status(job["id"], "cover_letter_ready", notes=f"Direct apply URL: {apply_url}")
    return False, "Submit button pending"

async def process_job(page, job):
    url = job["url"].rstrip("/")
    company = job["company"]
    title = job["title"]
    letter_text = load_cover_letter(job["cover_letter_path"])

    print(f"\n=======================================================")
    print(f"Target: [{job['match_score']}%] {company} - {title}")
    print(f"WTTJ URL: {url}")
    print(f"=======================================================")

    # 1. Inspect ATS metadata via WTTJ API
    meta = fetch_job_api_metadata(url)
    if not meta:
        print("[Apply] Could not retrieve job metadata from API. Skipping.")
        return False, "Metadata fetch failed"

    ats = meta["ats"]
    external_apply_url = meta["apply_url"]

    # 2. Check for External ATS Handlers
    if ats in ("external", "kombo") or (external_apply_url and "welcometothejungle" not in external_apply_url):
        target_apply_url = external_apply_url or url
        parsed_domain = urlparse(target_apply_url).netloc.lower()

        # Find registered handler for this external ATS
        handler = ats_registry.get_handler(target_apply_url)
        if handler:
            print(f"[ATS Engine] Found specialized handler: {handler.ats_name} for domain {parsed_domain}")
            job_payload = dict(job)
            job_payload["apply_url"] = target_apply_url
            success, msg = await handler.apply(page, job_payload, letter_text)
            
            # Record handler & domain in SQLite
            ats_registry.record_domain(
                domain=parsed_domain,
                handler_name=handler.ats_name,
                script_name=f"ats_handlers/{handler.__class__.__module__.split('.')[-1]}.py",
                success=success,
                notes=f"Used for {company} - {title}: {msg}"
            )

            if success:
                mark_application_status(job["id"], "applied", notes=f"Applied via {handler.ats_name} on {target_apply_url}")
                print(f"🎉 Application completed via {handler.ats_name}!")
                return True, f"Applied ({handler.ats_name})"
            else:
                mark_application_status(job["id"], "external_ats_review", notes=f"Direct External ATS link: {target_apply_url}")
                return True, "External ATS Tracked"

        else:
            # Domain without automated handler yet: record in database for development
            print(f"[ATS Engine] Unhandled external domain: {parsed_domain}. Recording in ats_automations...")
            ats_registry.record_domain(
                domain=parsed_domain,
                handler_name="GenericExternal",
                script_name="pending_handler_implementation",
                success=False,
                notes=f"Discovered via {company} ({url})"
            )
            notes = f"Direct External ATS link: {target_apply_url}"
            mark_application_status(job["id"], "external_ats_review", notes=notes)
            return True, "External ATS Recorded"

    # 3. Native WTTJ Application ('wkit')
    if ats == "wkit" or not external_apply_url:
        print(f"[ATS] Native Welcome to the Jungle ATS detected.")
        return await apply_wkit_native(page, job, meta)

    return False, "Unknown ATS"

def generate_weekly_markdown_report(processed_jobs):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    today_str = datetime.date.today().isoformat()
    report_file = REPORTS_DIR / f"cdi_report_{today_str}.md"

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT status, count(*) FROM applications GROUP BY status")
    stats = dict(cur.fetchall())

    cur.execute("""
        SELECT company, title, contract, match_score, status, url, notes, cover_letter_path
        FROM applications 
        WHERE status IN ('applied', 'external_ats_review', 'cover_letter_ready')
        ORDER BY match_score DESC, applied_at DESC
        LIMIT 30
    """)
    top_jobs = cur.fetchall()

    cur.execute("SELECT domain, name, handler_script, success_count FROM ats_automations ORDER BY success_count DESC")
    ats_records = cur.fetchall()

    content = f"""# 🚀 Daily Full-Stack & AI CDI Applications Digest ({today_str})
**Candidate:** Javier Monterroso | Paris, France
**Profile:** Senior Full-Stack & AI Engineer · LLM Systems · UI/UX (6+ years production)
**Target:** CDI Full-Time (from April 2027; Part-Time/Contract immediately) — English-speaking companies & French startups

---

## 📊 Summary Statistics
- **Directly Applied:** {stats.get('applied', 0)}
- **External ATS Portals (Ready with Tailored Letters):** {stats.get('external_ats_review', 0)}
- **Cover Letters Generated & Ready:** {stats.get('cover_letter_ready', 0)}
- **Total Pipeline Leads:** {sum(stats.values())}

---

## 🛠️ Automated ATS Handlers Registry
| Domain | Handler Name | Automation Script | Successes |
| :--- | :--- | :--- | :---: |
"""
    for ats_row in ats_records:
        content += f"| `{ats_row['domain']}` | **{ats_row['name']}** | `{ats_row['handler_script']}` | {ats_row['success_count']} |\n"

    content += """
---

## 🎯 High-Priority Opportunities
| Company | Role | Match | Status | Direct Apply Link | Tailored Letter |
| :--- | :--- | :---: | :---: | :--- | :--- |
"""

    for row in top_jobs:
        direct_link = row["notes"].replace("Direct External ATS link: ", "").replace("Direct apply URL: ", "").replace("Applied via PhenomWorkday on ", "").replace("Applied via Teamtailor on ", "").replace("Applied via SmartRecruiters on ", "") if row["notes"] else row["url"]
        letter_filename = Path(row["cover_letter_path"]).name if row["cover_letter_path"] else "Generated"
        status_badge = "✅ Applied" if row["status"] == "applied" else ("🔗 External ATS" if row["status"] == "external_ats_review" else "📝 Letter Ready")
        content += f"| **{row['company']}** | {row['title']} | **{row['match_score']}%** | {status_badge} | [Direct Apply]({direct_link}) | `{letter_filename}` |\n"

    report_file.write_text(content, encoding="utf-8")
    print(f"[Report] Generated weekly summary: {report_file}")
    return report_file

async def run_batch():
    from job_applier import run_pipeline_async
    print("[Pipeline] Scanning latest 24h CDI jobs and generating cover letters...")
    await run_pipeline_async()

    pending = get_pending_applications(limit=25, min_score=85)
    print(f"\n[Batch] Found {len(pending)} high-priority opportunities ready to process.")

    if not pending:
        print("[Batch] No pending applications ready.")
        generate_weekly_markdown_report([])
        return

    applied_count = 0
    external_count = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--headless=new",
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox"
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
            locale="fr-FR",
            viewport={"width": 1920, "height": 1080}
        )
        if SESSION_KEY:
            await context.add_cookies([{
                "name": "wttj_api_session_key",
                "value": SESSION_KEY,
                "domain": ".welcometothejungle.com",
                "path": "/"
            }])
        page = await context.new_page()

        for job in pending:
            ok, status_type = await process_job(page, job)
            if ok:
                if "Applied" in status_type:
                    applied_count += 1
                elif "External ATS" in status_type:
                    external_count += 1
            await asyncio.sleep(2)

        await browser.close()

    generate_weekly_markdown_report(pending)

    print(f"\n=======================================================")
    print(f"📊 Batch Summary:")
    print(f"   - Directly Applied: {applied_count}")
    print(f"   - External ATS Portals Processed: {external_count}")
    print(f"   - Total Opportunities Processed: {len(pending)}")
    print(f"=======================================================")

if __name__ == "__main__":
    asyncio.run(run_batch())
