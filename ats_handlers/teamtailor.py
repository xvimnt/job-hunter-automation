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
    domains = [
        "teamtailor.com",
        "careers.chapsvision.com",
        "silae-career.teamtailor.com",
        "careers.saegus.com",
        "carrieres.niji.fr",
        "payplug.teamtailor.com",
        "cybelangel.teamtailor.com",
        "indefi.teamtailor.com",
        "incenteev.teamtailor.com",
        "wiremind-1714146283.teamtailor.com",
        "joinus.numberly.com"
    ]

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
            if "/applications/new" not in page.url:
                try:
                    postuler_btn = page.locator("a[href$='/applications/new'], button:has-text('Postuler'), a:has-text('Postuler'), button:has-text('Apply'), a:has-text('Apply')").first
                    if await postuler_btn.count() > 0 and await postuler_btn.is_visible():
                        await postuler_btn.click()
                        await asyncio.sleep(3.5)
                except Exception:
                    pass

            # 3. Upload CV first so auto-parsing happens before filling personal info & questions
            if self.cv_path.exists():
                file_input = page.locator("input#candidate_resume_remote_url, input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(3.5)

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
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(value)
                except Exception:
                    pass

            # 4b. Answer qualifying questions (radio buttons, text inputs, textareas, checkboxes)
            try:
                await page.evaluate("""() => {
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name));
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n);
                        if (!grp.some(r => r.checked)) {
                            const yesR = grp.find(r => r.value === 'true' || (r.parentElement && r.parentElement.innerText.toLowerCase().includes('oui')) || (r.parentElement && r.parentElement.innerText.toLowerCase().includes('yes')));
                            if (yesR) yesR.click();
                            else grp[0].click();
                        }
                    }
                }""")
            except Exception:
                pass

            # 4c. Fill any custom text questions, date inputs, or textareas in Teamtailor
            try:
                date_inps = page.locator("input[type='date']:visible")
                d_cnt = await date_inps.count()
                for i in range(d_cnt):
                    await date_inps.nth(i).fill("2026-09-01")

                custom_inps = page.locator("input[type='text']:visible, textarea:visible")
                c_cnt = await custom_inps.count()
                for i in range(c_cnt):
                    el = custom_inps.nth(i)
                    nm = (await el.get_attribute("name") or "").lower()
                    if any(k in nm for k in ["first_name", "last_name", "email", "phone", "cover_letter"]):
                        continue
                    val = await el.input_value()
                    if val and len(val.strip()) > 0:
                        continue
                    lbl = await el.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : e.closest('div')?.innerText || '')")
                    l_low = lbl.lower()
                    if "linkedin" in l_low:
                        await el.fill("https://www.linkedin.com/in/xvimnt")
                    elif "github" in l_low or "portfolio" in l_low:
                        await el.fill("https://github.com/xvimnt")
                    elif any(k in l_low for k in ["durée", "duration"]):
                        await el.fill("6 mois")
                    elif any(k in l_low for k in ["date", "disponib", "start", "quand"]):
                        await el.fill("Immédiatement / dès que possible pour 6 mois")
                    elif any(k in l_low for k in ["salaire", "salary", "rémunération"]):
                        await el.fill("Selon la grille de l'entreprise")
                    else:
                        await el.fill("Ingénieur IA & Logiciel (ECE Paris / Bac+3) avec 6+ ans d'expérience en développement Python, FastAPI, LLM/RAG et agents autonomes.")
            except Exception:
                pass

            # 6. Cover letter
            if cover_letter_text:
                try:
                    cl_box = page.locator("#candidate_job_applications_attributes_0_cover_letter, textarea[name*='cover_letter']").first
                    if await cl_box.count() > 0 and await cl_box.is_visible():
                        await cl_box.fill(cover_letter_text)
                except Exception:
                    pass

            # 7. Consent checkbox via JS click
            try:
                await page.evaluate("""() => {
                    const cbs = Array.from(document.querySelectorAll("input#candidate_consent_given, input[name*='consent']"));
                    for (const cb of cbs) {
                        if (!cb.checked) {
                            cb.click();
                            cb.checked = true;
                            cb.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                }""")
            except Exception:
                pass

            # 8. Submit
            submit_btn = page.locator("input[type='submit'][name='commit'], button[type='submit']:has-text('Envoyer'), button:has-text('Envoyer ma candidature'), button[type='submit']:has-text('Submit')").first
            if await submit_btn.count() > 0:
                print(f"[{self.ats_name}] Submitting application form...", flush=True)
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()
                await asyncio.sleep(7)

                # Verify confirmation
                body_text = (await page.inner_text("body")).lower()
                success_keywords = ["merci", "thank you", "candidature envoyée", "bien reçue", "candidature a bien été", "vérifiez votre adresse", "email_verification_needed"]
                if any(k in body_text for k in success_keywords) or "email_verification_needed" in page.url:
                    return True, "Application Submitted (Verification/Confirmation Email Sent)"

            return False, "Could not confirm submission on Teamtailor"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
