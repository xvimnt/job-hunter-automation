"""
Auto-generated ATS Handler for auditrevenue2026.teamtailor.com (Audit revenue).
Registered automatically in ats_automations.
"""
import asyncio
from playwright.async_api import Page

async def apply_auditrevenue2026(page: Page, url: str, cv_path: str, cover_letter_text: str = ""):
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    # Generic autofill applied by unified_ats_orchestrator
