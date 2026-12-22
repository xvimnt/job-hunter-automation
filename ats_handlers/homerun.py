"""
Standalone handler for Homerun ATS (*.homerun.co) application forms.
Follows BaseATSHandler; intentionally not registered in registry.py by subagent.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler
from ats_handlers.blocker_detector import detect_blocker


class HomerunHandler(BaseATSHandler):
    ats_name = "Homerun"
    domains = ["homerun.co"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "homerun.co" in domain.lower() or "homerun.co" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        await page.goto(url, wait_until="domcontentloaded", timeout=35000)
        await asyncio.sleep(2.5)

        blk = await detect_blocker(page)
        if blk["kind"] in ("captcha", "account_required", "closed"):
            return False, f"{blk['kind']}: {blk['reason']}"

        apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler'), a:has-text('Apply'), button:has-text('Apply')").first
        if await apply_btn.count() > 0 and await page.locator("#first_name").count() == 0:
            await apply_btn.click()
            await asyncio.sleep(3)

        await page.locator("#first_name").fill(self.candidate["first_name"])
        await page.locator("#last_name").fill(self.candidate["last_name"])
        await page.locator("#email").fill(self.candidate["email"])
        li = page.locator("#linkedin").first
        if await li.count() > 0:
            await li.fill(self.candidate["linkedin"])
        if self.cv_path.exists():
            await page.locator("#resume_files, input[type='file']").first.set_input_files(str(self.cv_path))
            await asyncio.sleep(2.5)

        next_btn = page.locator("button:has-text('Suivant'), button:has-text('Next'), button[type='submit']").first
        await next_btn.click()
        await asyncio.sleep(3.5)

        blk_pre = await detect_blocker(page)
        if blk_pre["kind"] != "form_actionable":
            return False, f"{blk_pre['kind']}: {blk_pre['reason']}"

        send_btn = page.locator("button:has-text('Envoyer votre candidature'), button:has-text('Send application'), button[type='submit']:visible").first
        if await send_btn.count() == 0:
            return False, "Homerun submit button not found on preview step"

        await send_btn.scroll_into_view_if_needed()
        await send_btn.click()
        await asyncio.sleep(6)

        blk_post = await detect_blocker(page)
        if blk_post["kind"] == "captcha":
            return False, f"captcha: {blk_post['reason']}"

        body = (await page.inner_text("body")).lower()
        if any(m in body for m in ["merci", "candidature envoyée", "bien reçue", "thank you for applying", "application received"]) or "step=3" in page.url.lower():
            return True, f"Confirmed on {page.url}"
        return False, f"Not confirmed on {page.url}"
