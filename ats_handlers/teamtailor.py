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
        "joinus.numberly.com",
        "careers.greenly.earth",
        "carrieres.creditagricoletechnologiesservices.com",
        "jobs.breega.com",
    ]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "teamtailor" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(2)

            # 0. Detect if already submitted (/thanks/ page or confirmation text)
            body_init = (await page.inner_text("body")).lower()
            if "/thanks/" in page.url.lower() or any(
                k in body_init
                for k in (
                    "thanks for applying",
                    "we have received your application",
                    "merci pour votre candidature",
                    "candidature a bien été",
                )
            ):
                return True, f"Already applied on Teamtailor ({page.url})"

            # 1. Accept cookies
            try:
                cookie_btn = page.locator("button:has-text('Accepter'), button:has-text('Accept'), button#onetrust-accept-btn-handler").first
                if await cookie_btn.count() > 0:
                    await cookie_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # 2. Click "Postuler" / "Apply" / "Rejoindre" up to 2 hops if form is not visible yet
            for _ in range(2):
                if await page.locator("#candidate_first_name:visible").count() > 0:
                    break
                try:
                    postuler_btn = page.locator(
                        "a[href$='/applications/new'], "
                        "button:has-text('Postuler'), a:has-text('Postuler'), "
                        "button:has-text('Rejoindre'), a:has-text('Rejoindre'), "
                        "button:has-text('Apply'), a:has-text('Apply')"
                    ).first
                    if await postuler_btn.count() > 0 and await postuler_btn.is_visible():
                        await postuler_btn.click()
                        await asyncio.sleep(3.5)
                    else:
                        break
                except Exception:
                    break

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

            # 4b. Answer qualifying questions (radio buttons, selects, text inputs, textareas)
            try:
                await page.evaluate("""() => {
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name).filter(Boolean));
                    const radioLabel = (r) => {
                        if (r.labels && r.labels[0]) return r.labels[0].innerText.trim().toLowerCase();
                        const p = r.closest('label') || r.parentElement;
                        return (p ? p.innerText : '').trim().toLowerCase();
                    };
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n && r.offsetParent !== null);
                        if (!grp.length || grp.some(r => r.checked)) continue;
                        const qBox = grp[0].closest('fieldset, .question, [class*="question"], li, div');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        let chosen = null;
                        if (qText.includes('rqth') || qText.includes('handicap') || qText.includes('disability')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t.includes('do not') || t.includes('non') || t === 'no' || t.includes('pas');
                            });
                        } else if (qText.includes('french') || qText.includes('français') || qText.includes('english') || qText.includes('anglais') || qText.includes('language') || qText.includes('langue')) {
                            chosen = grp.find(r => radioLabel(r).includes('c1')) || grp.find(r => radioLabel(r).includes('c2')) || grp.find(r => radioLabel(r).includes('b2'));
                        } else if (qText.includes('sponsorship') || qText.includes('visa') || qText.includes('require a')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t === 'no' || t === 'non' || t.includes('do not');
                            });
                        } else {
                            chosen = grp.find(r => r.value === 'true' || radioLabel(r) === 'oui' || radioLabel(r) === 'yes' || radioLabel(r).startsWith('oui') || radioLabel(r).startsWith('yes'));
                        }
                        (chosen || grp[0]).click();
                    }
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null) continue;
                        if (s.value && s.selectedIndex > 0) continue;
                        const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                        if (!opts.length) continue;
                        const qText = (s.closest('div, fieldset, li')?.innerText || '').toLowerCase();
                        let pick = null;
                        if (qText.includes('rqth') || qText.includes('sponsorship') || qText.includes('visa')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('no') || o.text.toLowerCase().includes('non'));
                        } else if (qText.includes('c1') || qText.includes('language') || qText.includes('langue')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('c1') || o.text.toLowerCase().includes('c2'));
                        } else {
                            pick = opts.find(o => ['yes', 'oui', 'ece', '6 mois', '6 months'].some(k => o.text.toLowerCase().includes(k)));
                        }
                        s.value = (pick || opts[0]).value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }""")
            except Exception:
                pass

            # 4c. Fill any custom text questions, date inputs, or textareas in Teamtailor
            try:
                date_inps = page.locator("input[type='date']:visible")
                d_cnt = await date_inps.count()
                for i in range(d_cnt):
                    await date_inps.nth(i).fill("2027-01-04")

                custom_inps = page.locator("input[type='text']:visible, textarea:visible")
                c_cnt = await custom_inps.count()
                for i in range(c_cnt):
                    el = custom_inps.nth(i)
                    nm = (await el.get_attribute("name") or "").lower()
                    el_id = (await el.get_attribute("id") or "").lower()
                    el_type = (await el.get_attribute("type") or "").lower()
                    if el_type == "search" or "iti-" in el_id:
                        continue
                    if any(k in nm for k in ["first_name", "last_name", "email", "phone", "cover_letter"]):
                        continue
                    val = await el.input_value()
                    if val and len(val.strip()) > 0:
                        continue
                    lbl = await el.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : e.closest('div')?.innerText || '')")
                    l_low = lbl.lower()
                    if "location" in nm or "location" in el_id or any(k in l_low for k in ["adresse", "address", "ville", "city", "location"]):
                        await el.fill(f"{self.candidate['city']}, France")
                        await asyncio.sleep(0.8)
                        opt = page.locator("[role='option']:visible, .pac-item:visible").first
                        if await opt.count() > 0:
                            await opt.click()
                    elif "linkedin" in l_low:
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

            # 7. Required consent checkbox cleanly via Playwright check / JS click
            try:
                consent_cb = page.locator("input#candidate_consent_given").first
                if await consent_cb.count() > 0:
                    if not await consent_cb.is_checked():
                        await consent_cb.check(force=True)
                else:
                    await page.evaluate("""() => {
                        const cb = document.querySelector("input#candidate_consent_given, input[name='candidate[consent_given]']:not([type='hidden'])");
                        if (cb && !cb.checked) {
                            cb.click();
                            cb.checked = true;
                            cb.dispatchEvent(new Event('change', { bubbles: true }));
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
                import re
                body_text = (await page.inner_text("body")).lower()
                success_keywords = [
                    "verify your email", "check your email", "check your inbox", "confirm your email",
                    "application sent", "application submitted", "we have received", "successfully submitted",
                    "merci", "thank you", "candidature envoyée", "bien reçue", "candidature a bien été",
                    "vérifiez votre adresse", "email_verification_needed",
                ]
                errs = []
                try:
                    raw_errs = await page.locator("[class*='error']:visible, [role='alert']:visible").all_inner_texts()
                    errs = [e.strip() for e in raw_errs if e.strip()]
                except Exception:
                    pass
                has_uuid_url = bool(re.search(r"/applications/[0-9a-f-]{16,}", page.url)) and "/applications/new" not in page.url
                dup_markers = ("already applied", "déjà postulé", "already exists for this job", "avez déjà candidaté")
                if any(k in body_text for k in dup_markers) or any(any(k in e.lower() for k in dup_markers) for e in errs):
                    return True, f"Already applied on Teamtailor ({page.url})"
                if any(k in body_text for k in success_keywords) or "email_verification_needed" in page.url or (has_uuid_url and not errs):
                    return True, f"Application Submitted (Confirmation on {page.url})"
                if errs:
                    print(f"[{self.ats_name}] Validation errors: {errs[:5]}", flush=True)

            return False, "Could not confirm submission on Teamtailor"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
