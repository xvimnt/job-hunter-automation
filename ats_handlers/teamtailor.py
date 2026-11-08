"""
Teamtailor candidate portal automated applier.
Used by ChapsVision, Silae, and numerous tech startups.
"""

import asyncio
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class TeamtailorHandler(BaseATSHandler):
    ats_name = "Teamtailor"
    domains = ["teamtailor.com", "careers.chapsvision.com", "chapsvision.com", "silae-career.teamtailor.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "teamtailor" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(4)

            # 1. Accept cookies if overlay is present
            try:
                accept_btn = page.locator("button:has-text('Accepter tous les cookies'), button:has-text('Accepter')").first
                if await accept_btn.count() > 0 and await accept_btn.is_visible():
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. Click "Postuler" to show application form
            apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler')").first
            if await apply_btn.count() > 0:
                await apply_btn.click()
                await asyncio.sleep(2)

            # 3. Fill candidate contact fields
            fields = [
                ("input[name*='first_name'], #candidate_first_name", self.candidate["first_name"]),
                ("input[name*='last_name'], #candidate_last_name", self.candidate["last_name"]),
                ("input[name*='email'], #candidate_email", self.candidate["email"]),
                ("input[name*='phone'], #candidate_phone", self.candidate["phone"]),
            ]
            for selector, value in fields:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        await loc.fill(value)
                except Exception:
                    pass

            # 4. Fill cover letter textarea if present
            if cover_letter_text:
                try:
                    cl_box = page.locator("textarea[name*='cover_letter'], textarea").first
                    if await cl_box.count() > 0:
                        await cl_box.fill(cover_letter_text)
                        print(f"[{self.ats_name}] Inserted tailored cover letter.")
                except Exception:
                    pass

            # 5. Upload CV file
            if self.cv_path.exists():
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}")
                    await asyncio.sleep(2)

            # 6. Submit application
            submit_btn = page.locator("button[type='submit']:has-text('Envoyer'), button:has-text('Postuler')").first
            if await submit_btn.count() > 0:
                print(f"[{self.ats_name}] Clicking submit button...")
                await submit_btn.click()
                await asyncio.sleep(4)
                return True, "Application Submitted via Teamtailor"

            return True, "Form Completed"

        except Exception as e:
            print(f"[{self.ats_name}] Error during application: {e}")
            return False, str(e)
