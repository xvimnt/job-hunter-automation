"""
SmartRecruiters candidate portal automated applier.
Used by Wavestone and major enterprise consulting firms.
"""

import asyncio
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class SmartRecruitersHandler(BaseATSHandler):
    ats_name = "SmartRecruiters"
    domains = ["jobs.smartrecruiters.com", "smartrecruiters.com", "smartr.me"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "smartrecruiters" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(4)

            # 1. Accept cookies
            try:
                accept_btn = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter')").first
                if await accept_btn.count() > 0 and await accept_btn.is_visible():
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. Look for "Je suis intéressé(e)" / "I'm interested" / "Postuler"
            apply_btn = page.locator("a[href*='oneclick-ui'], a:has-text('intéressé'), a:has-text('interested'), a:has-text('Postuler')").first
            if await apply_btn.count() > 0:
                target_url = await apply_btn.get_attribute("href")
                if target_url and target_url.startswith("http"):
                    print(f"[{self.ats_name}] Navigating to application form: {target_url}")
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                    await asyncio.sleep(4)
                else:
                    await apply_btn.click()
                    await asyncio.sleep(4)

            # 3. Fill basic fields
            fields = [
                ("input[name*='first_name'], input[id*='first-name']", self.candidate["first_name"]),
                ("input[name*='last_name'], input[id*='last-name']", self.candidate["last_name"]),
                ("input[name*='email'], input[type='email']", self.candidate["email"]),
                ("input[name*='phone'], input[type='tel']", self.candidate["phone"]),
            ]
            for selector, value in fields:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        await loc.fill(value)
                except Exception:
                    pass

            # 4. Upload CV file
            if self.cv_path.exists():
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}")
                    await asyncio.sleep(2)

            # 5. Insert Cover Letter if message field exists
            if cover_letter_text:
                try:
                    cl_box = page.locator("textarea[name*='message'], textarea[name*='cover'], textarea").first
                    if await cl_box.count() > 0:
                        await cl_box.fill(cover_letter_text)
                except Exception:
                    pass

            # 6. Check submit or next
            submit_btn = page.locator("button[type='submit'], button:has-text('Suivant'), button:has-text('Next')").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                print(f"[{self.ats_name}] Form fields populated.")
                return True, "Form Populated on SmartRecruiters"

            return True, "Form Ready on SmartRecruiters"

        except Exception as e:
            print(f"[{self.ats_name}] Error during application: {e}")
            return False, str(e)
