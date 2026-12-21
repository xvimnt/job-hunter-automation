"""
Standalone ATS Handler for Pauwels Consulting (www.pauwelsconsulting.com).
Inherits from BaseATSHandler. Does not modify registry.py.
"""

from pathlib import Path
from typing import Any, Dict, Tuple
from playwright.async_api import Page

from .base_handler import BaseATSHandler
from .blocker_detector import detect_blocker


class PauwelsConsultingHandler(BaseATSHandler):
    ats_name: str = "pauwelsconsulting"
    domains: list = ["www.pauwelsconsulting.com", "pauwelsconsulting.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        d = (domain or "").lower()
        return any(target in d for target in self.domains)

    async def _dismiss_cookies(self, page: Page) -> None:
        for sel in [
            "button:has-text('Accept all')",
            "button:has-text('Accept')",
            "button:has-text('Accepter')",
            "button[data-testid='uc-accept-all-button']",
        ]:
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click(timeout=2000)
                    await page.wait_for_timeout(400)
                    return
            except Exception:
                continue

    async def apply(
        self,
        page: Page,
        job: Dict[str, Any],
        cover_letter_text: str = "",
        dry_run: bool = False,
    ) -> Tuple[bool, str]:
        target_url = job.get("target_url") or job.get("url") or ""
        if not target_url:
            return False, "Missing target URL"

        await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2500)
        await self._dismiss_cookies(page)

        blocker = await detect_blocker(page)
        if blocker["kind"] != "form_actionable":
            return False, f"Blocked ({blocker['kind']}): {blocker['reason']}"

        first_name_loc = page.locator("input[name='first_name']").first
        if await first_name_loc.count() == 0:
            apply_link = page.locator("a:has-text('Apply now'), a:has-text('Postuler')").first
            if await apply_link.count() > 0:
                await apply_link.click()
                await page.wait_for_timeout(1500)

        await first_name_loc.wait_for(state="visible", timeout=10000)

        first_name = self.candidate.get("first_name", "")
        last_name = self.candidate.get("last_name", "")
        email = self.candidate.get("email", "")
        phone = self.candidate.get("phone") or self.candidate.get("phone_local", "")

        await first_name_loc.fill(first_name)
        await page.locator("input[name='last_name']").first.fill(last_name)
        await page.locator("input[name='email_addresses.0.address']").first.fill(email)
        await page.locator("input[name='phone_numbers.0.number']").first.fill(phone)

        if self.cv_path and Path(self.cv_path).exists():
            await page.locator("input[type='file'][name='resume']").first.set_input_files(
                str(self.cv_path)
            )
            await page.wait_for_timeout(800)

        gdpr = page.locator("input[type='checkbox'][name='gdpr']").first
        if await gdpr.count() > 0:
            try:
                if not await gdpr.is_checked():
                    # Radix/custom hidden checkbox: click sibling button[role='checkbox'] if present
                    role_cb = page.locator("button[role='checkbox']:visible").first
                    if await role_cb.count() > 0:
                        if (await role_cb.get_attribute("aria-checked")) != "true":
                            await role_cb.click(timeout=3000)
                    else:
                        await gdpr.evaluate("el => { el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true })); }")
            except Exception:
                await gdpr.evaluate("el => { el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true })); }")

        submit_btn = page.locator("button:has-text('Submit'), button[type='submit']").first
        if await submit_btn.count() == 0:
            return False, "Submit button not found on Pauwels Consulting form"

        if dry_run:
            is_enabled = await submit_btn.is_enabled()
            return True, f"dry_run_ok: all fields filled, cv attached, submit_enabled={is_enabled}"

        await submit_btn.click()
        await page.wait_for_timeout(4000)

        body_lower = (await page.evaluate("() => document.body ? document.body.innerText.toLowerCase() : ''"))
        success_markers = [
            "thank you for applying",
            "thanks for applying",
            "application received",
            "merci pour votre candidature",
            "candidature envoyée",
        ]
        if any(m in body_lower for m in success_markers):
            return True, "Confirmed applied on Pauwels Consulting"

        post_blocker = await detect_blocker(page)
        if post_blocker["kind"] != "form_actionable":
            return False, f"Post-submit blocked ({post_blocker['kind']}): {post_blocker['reason']}"

        return False, "Submit clicked but no confirmation message detected"
