"""
Auto-generated ATS Handler for capgemini-service-sas.contactrh.com (Capgemini).
Registered automatically in ats_automations.
"""
import asyncio
from playwright.async_api import Page

async def apply_capgemini_service_sas(page: Page, url: str, cv_path: str, cover_letter_text: str = ""):
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    # Generic autofill applied by unified_ats_orchestrator
