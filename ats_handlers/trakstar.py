"""
Standalone handler for Trakstar Hire (hire.trakstar.com) application forms.
Follows BaseATSHandler; intentionally not registered in registry.py by subagent.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler
from ats_handlers.blocker_detector import detect_blocker


class TrakstarHandler(BaseATSHandler):
    ats_name = "Trakstar"
    domains = ["hire.trakstar.com", "87secondsgroup.hire.trakstar.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "hire.trakstar.com" in domain.lower() or "hire.trakstar.com" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        await page.goto(url, wait_until="domcontentloaded", timeout=40000)
        await asyncio.sleep(3)

        blk = await detect_blocker(page)
        if blk["kind"] in ("captcha", "account_required", "closed"):
            return False, f"{blk['kind']}: {blk['reason']}"

        await page.locator("#id_candidate_first_name, input[name='candidate_first_name']").first.fill(self.candidate["first_name"])
        await page.locator("#id_candidate_last_name, input[name='candidate_last_name']").first.fill(self.candidate["last_name"])
        await page.locator("#id_candidate_email, input[name='candidate_email']").first.fill(self.candidate["email"])
        await page.locator("#id_candidate_phone, input[name='candidate_phone']").first.fill(self.candidate["phone"])

        if self.cv_path.exists():
            fi = page.locator("#id_resume, input[type='file']").first
            if await fi.count() > 0:
                await fi.set_input_files(str(self.cv_path))
                await asyncio.sleep(1.5)

        # Custom questions (salary, availability, etc.)
        inps = page.locator("input[type='text']:visible, textarea:visible")
        for i in range(await inps.count()):
            el = inps.nth(i)
            nm = (await el.get_attribute("name") or "").lower()
            if nm in ("candidate_first_name", "candidate_last_name", "candidate_email", "candidate_phone"):
                continue
            if (await el.input_value()).strip():
                continue
            if any(k in nm for k in ("salar", "remun", "rémun", "comp")):
                await el.fill("65000")
            elif any(k in nm for k in ("disponib", "preavis", "préavis", "availab", "notice", "start")):
                await el.fill("Temps partiel immédiatement ; temps plein (CDI) dès avril 2027. Aucun préavis.")
            else:
                await el.fill("Senior Full-Stack & AI Engineer, 6+ years production experience.")

        sub = page.locator("#input_application_form_submit, input[type='submit'][value*='Submit' i], button[type='submit']").first
        if await sub.count() == 0:
            return False, "Trakstar submit button not found"

        await sub.scroll_into_view_if_needed()
        await sub.click()
        await asyncio.sleep(6)

        blk_after = await detect_blocker(page)
        if blk_after["kind"] == "captcha":
            return False, f"captcha: {blk_after['reason']}"

        body = (await page.inner_text("body")).lower()
        ok = ["thank you for applying", "thanks for applying", "application has been submitted", "application received",
              "successfully submitted", "we have received your application", "merci pour votre candidature"]
        if any(m in body for m in ok) or "thank" in page.url.lower() or "confirmation" in page.url.lower():
            return True, f"Confirmed on {page.url}"
        errs = [e.strip() for e in await page.locator(".errorlist:visible, [class*='error']:visible, [role='alert']:visible").all_inner_texts() if e.strip()]
        return False, f"Not confirmed on {page.url}; errors={errs[:4]}"
