"""
Phenom People / Workday candidate portal handler (Thales, Safran, Siemens, etc.)
Navigates full 3-step application flow with confirmed submission.
Uses change event dispatching for Aurelia framework two-way bindings.
"""

import asyncio
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class PhenomWorkdayHandler(BaseATSHandler):
    ats_name = "PhenomWorkday"
    domains = ["careers.thalesgroup.com", "safran-group.com", "jobs.siemens.com", "myworkdayjobs.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "jobSeqNo=" in url or "source=WORKDAY" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3)

            # 1. Accept cookies
            try:
                accept_btn = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter')").first
                if await accept_btn.count() > 0 and await accept_btn.is_visible():
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. If landing page, click Postuler
            if "step=" not in page.url:
                apply_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler'), a.btn-apply").first
                if await apply_btn.count() > 0 and await apply_btn.is_visible():
                    await apply_btn.click()
                    await asyncio.sleep(4)

            # ==========================================
            # STEP 1: Personal Information
            # ==========================================
            try:
                st = page.locator("select#sourceType").first
                if await st.count() > 0:
                    await st.select_option(value="Job Board")
                    await st.dispatch_event("change")
                    await asyncio.sleep(1)
                
                asrc = page.locator("select#applicantSource").first
                if await asrc.count() > 0:
                    wttj_opt = asrc.locator("option:has-text('Welcome to the jungle')").first
                    if await wttj_opt.count() > 0:
                        val = await wttj_opt.get_attribute("value")
                        if val:
                            await asrc.select_option(value=val)
                    else:
                        await asrc.select_option(index=1)
                    await asrc.dispatch_event("change")
            except Exception:
                pass

            # Fill personal fields
            field_mappings = [
                ("input[id='cntryFields.firstName'], input[name='firstName']", self.candidate["first_name"]),
                ("input[id='cntryFields.lastName'], input[name='lastName']", self.candidate["last_name"]),
                ("input[id='cntryFields.addressLine1']", self.candidate["city"]),
                ("input[id='cntryFields.postalCode']", "75001"),
                ("input[id='email'], input[type='email']", self.candidate["email"]),
                ("input[id='phoneWidget.phoneNumber'], input[name='phone']", self.candidate["phone"]),
            ]
            for selector, value in field_mappings:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        await loc.fill(value)
                        await loc.dispatch_event("change")
                except Exception:
                    pass

            # Select region reference (Paris / Île-de-France)
            try:
                reg = page.locator("select[id='cntryFields.regionReference']").first
                if await reg.count() > 0:
                    await reg.select_option(value="FRA-75")
                    await reg.dispatch_event("change")
            except Exception:
                pass

            # Select device type (Mobile)
            try:
                dev = page.locator("select#deviceType").first
                if await dev.count() > 0:
                    await dev.select_option(value="Mobile")
                    await dev.dispatch_event("change")
            except Exception:
                pass

            # Handle FitScore and Opt-in checkboxes cleanly via JS
            try:
                await page.evaluate("""() => {
                    const yes = document.getElementById("fitScoreYes");
                    const no = document.getElementById("fitScoreNo");
                    if (yes && !yes.checked) yes.click();
                    if (no) {
                        no.required = false;
                        no.removeAttribute("required");
                        no.removeAttribute("aria-required");
                    }
                    const share = document.getElementById("shareProfile");
                    if (share && !share.checked) share.click();
                    const comm = document.getElementById("emailCommunication");
                    if (comm && !comm.checked) comm.click();
                }""")
            except Exception:
                pass

            # Upload CV file
            if self.cv_path.exists():
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}")
                    await asyncio.sleep(2)

            # Advance from Step 1 -> Step 2
            print(f"[{self.ats_name}] Advancing to Step 2 (Voluntary disclosures)...")
            await page.locator("#next").click()
            
            # Wait for Step 2 URL transition
            for _ in range(12):
                await asyncio.sleep(1)
                if "step=2" in page.url or "voluntaryInformation" in page.url:
                    break

            # ==========================================
            # STEP 2: Voluntary Disclosures / EEO
            # ==========================================
            if "step=2" in page.url or "voluntaryInformation" in page.url:
                try:
                    gender_select = page.locator("select[id*='genderIdentity']").first
                    if await gender_select.count() > 0 and await gender_select.is_visible():
                        await gender_select.select_option(label="Homme")
                        await gender_select.dispatch_event("change")
                        await asyncio.sleep(1)
                except Exception:
                    pass

                print(f"[{self.ats_name}] Advancing to Step 3 (Review & Submit)...")
                await page.locator("#next, button:has-text('Suivant')").first.click()
                for _ in range(12):
                    await asyncio.sleep(1)
                    if "step=3" in page.url or "applicationReview" in page.url:
                        break

            # ==========================================
            # STEP 3: Review & Final Submission
            # ==========================================
            if "step=3" in page.url or "applicationReview" in page.url:
                print(f"[{self.ats_name}] Clicking Soumettre (Final Submit)...")
                await page.locator("button:has-text('Soumettre')").first.click()
                
                # Wait for thank you URL or confirmation text
                for _ in range(15):
                    await asyncio.sleep(1)
                    if "applythankyou" in page.url or "status=success" in page.url:
                        break

                body_text = (await page.inner_text("body")).lower()
                success_keywords = ["merci", "demande réussie", "succesfully been submitted", "candidature enregistrée", "thank you"]
                if any(k in body_text for k in success_keywords) or "applythankyou" in page.url or "status=success" in page.url:
                    print(f"[{self.ats_name}] Submission verified successfully!")
                    return True, "Application Submitted & Confirmed by Workday"

            return False, f"Could not confirm submission on Workday (Final URL: {page.url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
