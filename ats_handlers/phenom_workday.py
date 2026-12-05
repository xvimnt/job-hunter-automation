"""
Phenom People / Workday candidate portal handler (Thales, Safran, Siemens, etc.)
Navigates full 3-step application flow with confirmed submission.
Uses change event dispatching for Aurelia framework two-way bindings.
"""

import asyncio
import urllib.parse
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class PhenomWorkdayHandler(BaseATSHandler):
    ats_name = "PhenomWorkday"
    domains = ["careers.thalesgroup.com", "careers.gehealthcare.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain.lower() or d in url.lower() for d in self.domains) or "jobSeqNo=" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3)

            # 1. Accept cookies
            for c_sel in (
                "button#onetrust-accept-btn-handler",
                "button:has-text('Accept All')",
                "button:has-text('Accepter')",
                "button:has-text('Accept')",
            ):
                try:
                    accept_btn = page.locator(c_sel).first
                    if await accept_btn.count() > 0 and await accept_btn.is_visible():
                        await accept_btn.click()
                        await asyncio.sleep(1)
                        break
                except Exception:
                    pass

            if page.url.rstrip("/").endswith("/comment-postuler") and "jobSeqNo=" not in page.url and await page.locator("#next").count() == 0:
                return False, f"PhenomWorkday generic info page (no jobSeqNo): {page.url}"

            # 2. If landing page, follow jobSeqNo= link or click Apply Now / Postuler
            if "step=" not in page.url and "apply?" not in page.url.lower():
                seq_link = page.locator("a[href*='jobSeqNo=']:visible").first
                if await seq_link.count() > 0:
                    href = await seq_link.get_attribute("href")
                    if href:
                        await page.goto(urllib.parse.urljoin(page.url, href), wait_until="domcontentloaded", timeout=35000)
                        await asyncio.sleep(4)
                else:
                    apply_btn = page.locator(
                        "a:has-text('Apply Now'):visible, button:has-text('Apply Now'):visible, "
                        "a:has-text('Postuler'):visible, button:has-text('Postuler'):visible, a.btn-apply:visible"
                    ).first
                    if await apply_btn.count() > 0:
                        await apply_btn.click()
                        await asyncio.sleep(4)

            # ==========================================
            # STEP 1: Personal Information
            # Upload CV FIRST so auto-parse doesn't wipe our fields!
            # ==========================================
            if self.cv_path.exists():
                file_input = page.locator("input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV first: {self.cv_path.name}")
                    await asyncio.sleep(4)

            try:
                st = page.locator("select#sourceType").first
                if await st.count() > 0:
                    await st.select_option(value="Job Board")
                    await st.dispatch_event("change")
                    await asyncio.sleep(1.5)
                
                asrc = page.locator("select#applicantSource").first
                if await asrc.count() > 0:
                    await asrc.select_option(value="APPLICANT_SOURCE-3-810")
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

            # Select preferred name ('No'), region reference (FRA-75), cascading city, deviceType (Mobile), countryPhoneCode (FRA_33)
            try:
                pref = page.locator("select[id='cntryFields.preferredName']").first
                if await pref.count() > 0:
                    await pref.select_option(value="No")
                    await pref.dispatch_event("change")
            except Exception:
                pass

            try:
                reg = page.locator("select[id='cntryFields.regionReference']").first
                if await reg.count() > 0:
                    await reg.select_option(value="FRA-75")
                    await reg.dispatch_event("change")
                    await asyncio.sleep(1.2)
                    city_ref = page.locator("select[id='cntryFields.cityReference']").first
                    if await city_ref.count() > 0:
                        opts = await city_ref.locator("option").all()
                        picked = False
                        for o in opts:
                            txt = (await o.inner_text()).strip()
                            val = await o.get_attribute("value") or ""
                            if val and "paris" in txt.lower():
                                await city_ref.select_option(value=val)
                                await city_ref.dispatch_event("change")
                                picked = True
                                break
                        if not picked and len(opts) > 1:
                            val = await opts[1].get_attribute("value")
                            if val:
                                await city_ref.select_option(value=val)
                                await city_ref.dispatch_event("change")
            except Exception:
                pass

            try:
                dev = page.locator("select#deviceType").first
                if await dev.count() > 0:
                    await dev.select_option(value="Mobile")
                    await dev.dispatch_event("change")
                pcode = page.locator("select[id='phoneWidget.countryPhoneCode']").first
                if await pcode.count() > 0:
                    await pcode.select_option(value="FRA_33")
                    await pcode.dispatch_event("change")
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

            await asyncio.sleep(1)

            # Advance from Step 1 -> Step 2
            next_btn_1 = page.locator("#next, button:has-text('Next'):visible, button:has-text('Suivant'):visible").first
            if await next_btn_1.count() == 0:
                return False, f"PhenomWorkday form not found on {page.url}"
            print(f"[{self.ats_name}] Advancing to Step 2 (Voluntary disclosures)...")
            await next_btn_1.click()
            
            # Wait for Step 2 URL transition
            for _ in range(12):
                await asyncio.sleep(1)
                if "step=2" in page.url or "voluntaryInformation" in page.url:
                    break

            if "step=2" not in page.url and "voluntaryInformation" not in page.url:
                try:
                    errs = await page.locator(".error:visible, .phw-error:visible, [role='alert']:visible").all_inner_texts()
                    errs = [e.strip() for e in errs if e.strip()]
                    if errs:
                        print(f"[{self.ats_name}] Step 1 validation errors: {errs[:5]}")
                except Exception:
                    pass

            # ==========================================
            # STEP 2: Voluntary Disclosures / EEO
            # ==========================================
            if "step=2" in page.url or "voluntaryInformation" in page.url:
                try:
                    gender_select = page.locator("select[id*='genderIdentity']").first
                    if await gender_select.count() > 0 and await gender_select.is_visible():
                        for lbl_opt in ("Homme", "Male", "Man"):
                            try:
                                await gender_select.select_option(label=lbl_opt)
                                break
                            except Exception:
                                pass
                        await gender_select.dispatch_event("change")
                        await asyncio.sleep(1)
                except Exception:
                    pass

                print(f"[{self.ats_name}] Advancing to Step 3 (Review & Submit)...")
                await page.locator("#next, button:has-text('Next'):visible, button:has-text('Suivant'):visible").first.click()
                for _ in range(12):
                    await asyncio.sleep(1)
                    if "step=3" in page.url or "applicationReview" in page.url:
                        break

            # ==========================================
            # STEP 3: Review & Final Submission
            # ==========================================
            if "step=3" in page.url or "applicationReview" in page.url:
                print(f"[{self.ats_name}] Clicking Soumettre/Submit (Final Submit)...")
                await page.locator("button:has-text('Soumettre'):visible, button:has-text('Submit'):visible").first.click()
                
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
