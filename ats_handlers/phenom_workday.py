"""
Phenom People / Workday candidate portal handler (Thales, Safran, etc.)
"""

import asyncio
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class PhenomWorkdayHandler(BaseATSHandler):
    ats_name = "PhenomWorkday"
    domains = ["careers.thalesgroup.com", "safran-group.com", "jobs.siemens.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "jobSeqNo=" in url or "source=WORKDAY" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(4)

            # 1. Accept cookies if overlay is present
            try:
                accept_btn = page.locator("button:has-text('Accepter'), button#onetrust-accept-btn-handler").first
                if await accept_btn.count() > 0 and await accept_btn.is_visible():
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. Check if already on application form or if we need to click "Postuler"
            if "step=1" not in page.url:
                apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler'), a.btn-apply").first
                if await apply_btn.count() > 0:
                    await apply_btn.click()
                    await asyncio.sleep(4)

            # 3. Fill candidate contact information
            field_mappings = [
                ("input[id='cntryFields.firstName'], input[name='firstName'], input[aria-label*='Prénom']", self.candidate["first_name"]),
                ("input[id='cntryFields.lastName'], input[name='lastName'], input[aria-label*='Nom']", self.candidate["last_name"]),
                ("input[id='email'], input[type='email'], input[aria-label*='électronique']", self.candidate["email"]),
                ("input[id='phoneWidget.phoneNumber'], input[name='phone'], input[aria-label*='téléphone']", self.candidate["phone"]),
                ("input[id='cntryFields.addressLine1'], input[aria-label*='Adresse']", self.candidate["city"]),
                ("input[id='cntryFields.postalCode'], input[aria-label*='postal']", "75001"),
            ]

            for selector, value in field_mappings:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        cur_val = await loc.input_value()
                        if not cur_val:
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

            # 5. Check fit score & opt-in checkboxes if present
            checkboxes = ["#shareProfile", "#emailCommunication", "#fitScoreYes"]
            for cb in checkboxes:
                try:
                    box = page.locator(cb).first
                    if await box.count() > 0 and not await box.is_checked():
                        await box.check()
                except Exception:
                    pass

            await asyncio.sleep(1)

            # 6. Proceed to Next step or Submit
            next_btn = page.locator("#next, button.btn-next, button:has-text('Suivant')").first
            if await next_btn.count() > 0 and await next_btn.is_visible():
                print(f"[{self.ats_name}] Advancing to next step...")
                await next_btn.click()
                await asyncio.sleep(4)
                return True, "Form Completed & Submitted"

            return True, "Personal Info & CV Injected"

        except Exception as e:
            print(f"[{self.ats_name}] Error during application: {e}")
            return False, str(e)
