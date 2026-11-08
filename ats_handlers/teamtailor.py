"""
Teamtailor candidate portal handler.
Used by ChapsVision, Silae, and modern tech enterprises.
"""

import asyncio
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class TeamtailorHandler(BaseATSHandler):
    ats_name = "Teamtailor"
    domains = ["teamtailor.com", "careers.chapsvision.com", "silae-career.teamtailor.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "teamtailor" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(2)

            # 1. Accept cookies
            try:
                cookie_btn = page.locator("button:has-text('Accepter'), button:has-text('Accept'), button#onetrust-accept-btn-handler").first
                if await cookie_btn.count() > 0:
                    await cookie_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. Click "Postuler" / "Apply" if form is collapsed
            try:
                postuler_btn = page.locator("button:has-text('Postuler'), a:has-text('Postuler'), button:has-text('Apply')").first
                if await postuler_btn.count() > 0 and await postuler_btn.is_visible():
                    await postuler_btn.click()
                    await asyncio.sleep(2)
            except Exception:
                pass

            # 3. Answer qualifying questions (radio buttons: stage/alternance -> Oui/true)
            try:
                radio_yes = page.locator("input[type='radio'][value='true']").first
                if await radio_yes.count() > 0:
                    await radio_yes.check()
            except Exception:
                pass

            # 4. Fill personal info
            inputs = [
                ("#candidate_first_name, input[name*='first_name']", self.candidate["first_name"]),
                ("#candidate_last_name, input[name*='last_name']", self.candidate["last_name"]),
                ("#candidate_email, input[name*='email']", self.candidate["email"]),
                ("#candidate_phone, input[name*='phone']", self.candidate["phone"]),
            ]
            for selector, value in inputs:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        await loc.fill(value)
                except Exception:
                    pass

            # 5. Upload CV
            if self.cv_path.exists():
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}")
                    await asyncio.sleep(2)

            # 6. Cover letter
            if cover_letter_text:
                try:
                    cl_box = page.locator("#candidate_job_applications_attributes_0_cover_letter, textarea[name*='cover_letter']").first
                    if await cl_box.count() > 0:
                        await cl_box.fill(cover_letter_text)
                except Exception:
                    pass

            # 7. Consent checkbox
            try:
                consent = page.locator("#candidate_consent_given, input[name*='consent']").first
                if await consent.count() > 0 and not await consent.is_checked():
                    await consent.check()
            except Exception:
                pass

            # 8. Submit
            submit_btn = page.locator("input[type='submit'][name='commit'], button[type='submit']:has-text('Envoyer'), button:has-text('Envoyer ma candidature')").first
            if await submit_btn.count() > 0:
                print(f"[{self.ats_name}] Submitting application form...")
                await submit_btn.click()
                await asyncio.sleep(8)

                # Verify confirmation
                body_text = (await page.inner_text("body")).lower()
                success_keywords = ["merci", "thank you", "candidature envoyée", "bien reçue", "candidature a bien été", "vérifiez votre adresse", "email_verification_needed"]
                if any(k in body_text for k in success_keywords) or "email_verification_needed" in page.url:
                    return True, "Application Submitted (Verification/Confirmation Email Sent)"

            return False, "Could not confirm submission on Teamtailor"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
