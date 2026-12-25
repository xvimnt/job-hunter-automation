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
            await asyncio.sleep(4)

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

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ("already applied", "vous avez déjà postulé", "déjà postulé")):
                return True, f"Already applied on PhenomWorkday ({page.url})"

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
                ("input[id='phoneWidget.phoneNumber'], input[name='phone']", self.candidate["phone_local"]),
            ]
            for selector, value in field_mappings:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0:
                        await loc.fill(value)
                        await loc.dispatch_event("change")
                except Exception:
                    pass

            # Select region reference (FRA-75) and deviceType (Mobile) BEFORE filling phone if needed
            try:
                reg = page.locator("select[id='cntryFields.regionReference']").first
                if await reg.count() > 0:
                    await reg.select_option(value="FRA-75")
                    await reg.dispatch_event("change")
                    await asyncio.sleep(1.2)
            except Exception:
                pass

            try:
                dev = page.locator("select#deviceType").first
                if await dev.count() > 0:
                    await dev.select_option(value="Mobile")
                    await dev.dispatch_event("change")
                pcode = page.locator("select[id='phoneWidget.countryPhoneCode']").first
                if await pcode.count() > 0 and (await pcode.input_value()) != "FRA_33":
                    await pcode.select_option(value="FRA_33")
                    await pcode.dispatch_event("change")
            except Exception:
                pass

            # Handle FitScore checkbox cleanly via JS (leave optional marketing checkboxes untouched)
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
            
            # Wait for next step URL transition (3-step or 4-step flow, or immediate applythankyou)
            prev_url = page.url
            for _ in range(12):
                await asyncio.sleep(1)
                u_low = page.url.lower()
                if "applythankyou" in u_low and ("status=alreadyapplied" in u_low or "status=success" in u_low):
                    return True, f"Confirmed by PhenomWorkday ({page.url})"
                if page.url != prev_url and any(s in page.url for s in ("step=2", "jobSpecificQuestions", "voluntaryInformation", "applicationReview")):
                    break

            if page.url == prev_url and "step=1" in page.url:
                try:
                    errs = await page.locator(".error:visible, .phw-error:visible, [role='alert']:visible").all_inner_texts()
                    errs = [e.strip() for e in errs if e.strip()]
                    if errs:
                        print(f"[{self.ats_name}] Step 1 validation errors: {errs[:5]}")
                except Exception:
                    pass

            # ==========================================
            # INTERMEDIATE STEPS: jobSpecificQuestions / voluntaryInformation / etc.
            # Supports both 3-step and 4-step Phenom/Workday flows by checking stepname.
            # ==========================================
            for _step_iter in range(5):
                u_low = page.url.lower()
                if "applythankyou" in u_low and ("status=alreadyapplied" in u_low or "status=success" in u_low):
                    return True, f"Confirmed by PhenomWorkday ({page.url})"
                if "applicationreview" in u_low:
                    break

                if "voluntaryinformation" in u_low:
                    try:
                        for _ in range(5):
                            if await page.locator("select[id*='genderIdentity']").count() > 0:
                                break
                            await asyncio.sleep(1)
                        gender_select = page.locator("select[id*='genderIdentity']").first
                        if await gender_select.count() > 0 and await gender_select.is_visible():
                            picked_g = False
                            for lbl_opt in ("Homme", "Masculin", "Male", "Man", "Je préfère ne pas répondre", "Prefer not to say"):
                                try:
                                    await gender_select.select_option(label=lbl_opt)
                                    picked_g = True
                                    break
                                except Exception:
                                    pass
                            if not picked_g:
                                opts = await gender_select.locator("option").all()
                                for o in opts:
                                    val = (await o.get_attribute("value") or "").strip()
                                    if val:
                                        await gender_select.select_option(value=val)
                                        break
                            await gender_select.dispatch_event("change")
                            await asyncio.sleep(1)
                    except Exception:
                        pass
                elif "jobspecificquestions" in u_low:
                    print(f"[{self.ats_name}] On jobSpecificQuestions step, advancing (optional questions left blank)...")

                next_btn = page.locator("#next, button:has-text('Next'):visible, button:has-text('Suivant'):visible").first
                if await next_btn.count() == 0:
                    break

                prev_url = page.url
                print(f"[{self.ats_name}] Advancing from {prev_url.split('stepname=')[-1]}...")
                await next_btn.click()
                for _ in range(12):
                    await asyncio.sleep(1)
                    u_low = page.url.lower()
                    if "applythankyou" in u_low and ("status=alreadyapplied" in u_low or "status=success" in u_low):
                        return True, f"Confirmed by PhenomWorkday ({page.url})"
                    if page.url != prev_url:
                        break
                if page.url == prev_url:
                    try:
                        errs = await page.locator(".error:visible, .phw-error:visible, [role='alert']:visible").all_inner_texts()
                        errs = [e.strip() for e in errs if e.strip()]
                        if errs:
                            print(f"[{self.ats_name}] Step validation errors: {errs[:5]}")
                            return False, f"Validation error on {prev_url}: {'; '.join(errs[:3])}"
                    except Exception:
                        pass
                    break

            # ==========================================
            # FINAL STEP: Review & Final Submission
            # ==========================================
            if "applicationreview" in page.url.lower():
                submit_btn = page.locator("button:has-text('Soumettre'):visible, button:has-text('Submit'):visible").first
                print(f"[{self.ats_name}] Clicking Soumettre/Submit (Final Submit)...")
                await submit_btn.click()

                # Wait for thank you URL or confirmation text
                for _ in range(15):
                    await asyncio.sleep(1)
                    if "applythankyou" in page.url.lower() or "status=success" in page.url.lower():
                        break

                body_text = (await page.inner_text("body")).lower()
                success_keywords = ["merci", "demande réussie", "succesfully been submitted", "successfully been submitted", "candidature enregistrée", "thank you"]
                if any(k in body_text for k in success_keywords) or "applythankyou" in page.url.lower() or "status=success" in page.url.lower():
                    print(f"[{self.ats_name}] Submission verified successfully!")
                    return True, f"Application Submitted & Confirmed by PhenomWorkday ({page.url})"

            return False, f"Could not confirm submission on Workday (Final URL: {page.url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
