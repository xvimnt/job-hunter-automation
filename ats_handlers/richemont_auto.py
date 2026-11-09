"""
Auto-generated ATS Handler for richemont.wd3.myworkdayjobs.com (Richemont).
Registered automatically in ats_automations.
"""
import asyncio
from playwright.async_api import Page

async def apply_richemont(page: Page, url: str, cv_path: str, cover_letter_text: str = ""):
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    # Generic autofill applied by unified_ats_orchestrator
