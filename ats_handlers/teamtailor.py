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
        "careers.silae.com",
        "career.spendesk.com",
        "careers.wewardapp.com",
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
        "careers.iadvize.com",
        "carrieres.vapostore.com",
        "carriere.dhm-group.com",
        "careers.manomano.jobs",
        "careers.pasqal.com",
        "recrutement.talents-crit.com",
        "careers.lesnouvellesrecrues.fr",
        "careers.strangebee.com",
        "jobs.keyrus.fr",
    ]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "teamtailor" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            resp = None
            if url.rstrip("/") not in page.url.rstrip("/"):
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
                await asyncio.sleep(2)
            if resp and resp.status == 404:
                return False, f"Teamtailor job closed (404): {url}"

            # 0. Detect if closed or already submitted (/thanks/ page or confirmation text)
            body_init = (await page.inner_text("body")).lower()
            if any(k in body_init for k in ("this job is no longer available", "position has been closed", "cette offre n'est plus disponible", "page not found")):
                return False, f"Teamtailor job closed ({page.url})"
            if "/thanks/" in page.url.lower() or any(
                k in body_init
                for k in (
                    "thanks for applying",
                    "thank you for applying",
                    "we have received your application",
                    "merci pour votre candidature",
                    "candidature a bien été",
                )
            ):
                return True, f"Already applied on Teamtailor ({page.url})"

            # 1. Accept cookies (visible button only)
            try:
                cookie_btn = page.locator(
                    "button[data-action*='common--cookies--alert#acceptAll']:visible, "
                    "button#onetrust-accept-btn-handler:visible, "
                    "button:has-text('Accept all'):visible, "
                    "button:has-text('Accepter'):visible"
                ).first
                if await cookie_btn.count() > 0 and await cookie_btn.is_visible():
                    await cookie_btn.click()
                    await asyncio.sleep(0.8)
            except Exception:
                pass

            # 2. Click overlay trigger / Apply / Postuler up to 2 hops if form is not visible yet
            for _ in range(2):
                if await page.locator("#candidate_first_name:visible, #job-application-form:visible").count() > 0:
                    break
                try:
                    postuler_btn = page.locator(
                        "[data-careersite--jobs--form-overlay-target='coverButton']:visible, "
                        "[data-action*='showFormOverlay']:visible, "
                        "[data-careersite--jobs--form-overlay-target='floatingButton']:visible, "
                        "a[href$='/applications/new']:visible, "
                        "button:has-text('Postuler'):visible, a:has-text('Postuler'):visible, "
                        "button:has-text('Rejoindre'):visible, a:has-text('Rejoindre'):visible, "
                        "button:has-text('Apply'):visible, a:has-text('Apply'):visible"
                    ).first
                    if await postuler_btn.count() > 0 and await postuler_btn.is_visible():
                        await postuler_btn.click()
                        try:
                            await page.locator("#job-application-form, #candidate_first_name").first.wait_for(state="visible", timeout=10000)
                        except Exception:
                            await asyncio.sleep(3)
                    else:
                        # Direct fallback to /applications/new
                        base_u = page.url.split("?")[0].rstrip("/")
                        if "/applications/new" not in base_u and "/jobs/" in base_u:
                            await page.goto(f"{base_u}/applications/new", wait_until="domcontentloaded", timeout=30000)
                            await asyncio.sleep(2.5)
                        break
                except Exception:
                    break

            # 3. Answer qualifying questions FIRST (Teamtailor portals like Spendesk apply pointer-events-none until answered)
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
                        const qBox = grp[0].closest('fieldset, .question, [class*="question"], li');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        let chosen = null;
                        if (qText.includes('rqth') || qText.includes('handicap') || qText.includes('disability')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t.includes('do not') || t.includes('non') || t === 'no' || t.includes('pas');
                            });
                        } else if (qText.includes('gender') || qText.includes('genre') || qText.includes('sexe') || qText.includes('civilit')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t === 'male' || t === 'homme' || t === 'man' || t === 'm.' || t === 'monsieur' || t === 'mr' || t.startsWith('male') || t.startsWith('homme');
                            });
                        } else if (qText.includes('arabic') || qText.includes('arabe') || qText.includes('dutch') || qText.includes('néerlandais') || qText.includes('amsterdam')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t === 'no' || t === 'non' || t.startsWith('no ') || t.startsWith('non ');
                            });
                        } else if (qText.includes('legal right to work') || qText.includes('authorized to work') || qText.includes('eligible to work') || qText.includes('autorisé à travailler')) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t === 'yes' || t === 'oui' || r.value === 'true' || t.startsWith('yes') || t.startsWith('oui');
                            });
                        } else if (qText.includes('require') && (qText.includes('sponsorship') || qText.includes('visa'))) {
                            chosen = grp.find(r => {
                                const t = radioLabel(r);
                                return t === 'no' || t === 'non' || t.includes('do not');
                            });
                        } else if (qText.includes('french') || qText.includes('français') || qText.includes('english') || qText.includes('anglais') || qText.includes('spanish') || qText.includes('espagnol')) {
                            chosen = grp.find(r => radioLabel(r).includes('c1')) || grp.find(r => radioLabel(r).includes('c2')) || grp.find(r => radioLabel(r).includes('b2')) || grp.find(r => radioLabel(r) === 'yes' || radioLabel(r) === 'oui');
                        } else if (qText.includes('golang') || qText.includes('go ')) {
                            chosen = grp.find(r => radioLabel(r).includes('intermédiaire') || radioLabel(r).includes('intermediate')) || grp.find(r => radioLabel(r).includes('débutant') || radioLabel(r).includes('beginner'));
                        } else if (qText.includes('dynamodb') || qText.includes('clé-valeur') || qText.includes('key-value')) {
                            chosen = grp.find(r => radioLabel(r).includes('occasionnelle') || radioLabel(r).includes('quelques projets')) || grp.find(r => radioLabel(r).includes('intermédiaire'));
                        } else if (qText.includes('paris') || qText.includes('france') || qText.includes('remote') || qText.includes('télétravail') || qText.includes('hybrid') || qText.includes('hybride') || qText.includes('relocat') || qText.includes('cdi')) {
                            chosen = grp.find(r => r.value === 'true' || radioLabel(r) === 'oui' || radioLabel(r) === 'yes' || radioLabel(r).startsWith('oui') || radioLabel(r).startsWith('yes'));
                        } else if (qText.includes('language') || qText.includes('langue')) {
                            chosen = grp.find(r => radioLabel(r) === 'no' || radioLabel(r) === 'non');
                        } else {
                            chosen = grp.find(r => r.value === 'true' || radioLabel(r) === 'oui' || radioLabel(r) === 'yes' || radioLabel(r).startsWith('oui') || radioLabel(r).startsWith('yes'));
                        }
                        if (chosen) chosen.click();
                    }
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null) continue;
                        if (s.value && s.selectedIndex > 0) continue;
                        const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                        if (!opts.length) continue;
                        const qText = (s.closest('fieldset, .question, li, div')?.innerText || '').toLowerCase();
                        let pick = null;
                        if (qText.includes('rqth') || (qText.includes('require') && (qText.includes('sponsorship') || qText.includes('visa')))) {
                            pick = opts.find(o => o.text.toLowerCase().includes('no') || o.text.toLowerCase().includes('non'));
                        } else if (qText.includes('c1') || qText.includes('language') || qText.includes('langue')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('c1') || o.text.toLowerCase().includes('c2'));
                        } else {
                            pick = opts.find(o => ['yes', 'oui', 'cdi', 'full-time', 'full time', 'temps plein'].some(k => o.text.toLowerCase().includes(k)));
                        }
                        s.value = (pick || opts[0]).value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }""")
                await asyncio.sleep(0.8)
            except Exception:
                pass

            # 4. Upload CV first so auto-parsing happens before filling personal info
            if self.cv_path.exists():
                file_input = page.locator("#upload_resume_field input[type='file'], input[type='file'].dz-hidden-input, input[type='file']").first
                if await file_input.count() > 0:
                    await file_input.set_input_files(str(self.cv_path))
                    print(f"[{self.ats_name}] Uploaded CV: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(3.5)

            # 5. Fill personal info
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

            # 5a. Teamtailor autocomplete address (#candidate_location + hidden place fields)
            try:
                addr_inp = page.locator("input#candidate_location, input[name='candidate[location][query]']").first
                if await addr_inp.count() > 0 and await addr_inp.is_visible():
                    await addr_inp.scroll_into_view_if_needed()
                    await addr_inp.click()
                    await addr_inp.fill("")
                    await addr_inp.type(f"{self.candidate['city']}, France", delay=40)
                    await asyncio.sleep(1.5)
                    opt = page.locator("[role='option']:visible, .pac-item:visible, .tt-suggestion:visible, ul[id*='listbox'] li:visible").first
                    if await opt.count() > 0:
                        await opt.click()
                        await asyncio.sleep(0.5)
                    else:
                        await page.keyboard.press("ArrowDown")
                        await page.keyboard.press("Enter")
                        await asyncio.sleep(0.5)
                    # Fallback: populate hidden backing fields if still empty
                    await page.evaluate("""({addr, city, zip, country}) => {
                        const set = (id, v) => {
                            const el = document.getElementById(id);
                            if (el && !el.value) el.value = v;
                        };
                        set('candidate_address', addr);
                        set('candidate_city', city);
                        set('candidate_zip', zip);
                        set('candidate_country', country);
                        const q = document.getElementById('candidate_location');
                        if (q && !q.value) {
                            q.value = `${city}, ${country}`;
                            q.dispatchEvent(new Event('input', {bubbles: true}));
                            q.dispatchEvent(new Event('change', {bubbles: true}));
                        }
                    }""", {
                        "addr": self.candidate["address"],
                        "city": self.candidate["city"],
                        "zip": self.candidate["postal_code"],
                        "country": "France",
                    })
            except Exception:
                pass

            # 5b. Fill any custom text/url/number/date questions or textareas in Teamtailor
            try:
                date_inps = page.locator("input[type='date']:visible")
                d_cnt = await date_inps.count()
                for i in range(d_cnt):
                    await date_inps.nth(i).fill("2027-04-01")

                custom_inps = page.locator("input[type='text']:visible, input[type='url']:visible, input[type='number']:visible, textarea:visible")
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
                    lbl = await el.evaluate("""e => {
                        if (e.labels && e.labels[0]) return e.labels[0].innerText;
                        const forLbl = e.id ? document.querySelector(`label[for="${CSS.escape(e.id)}"]`) : null;
                        if (forLbl) return forLbl.innerText;
                        return e.closest('fieldset, .question, li, div')?.innerText || '';
                    }""")
                    l_low = lbl.lower()
                    if el_type == "number":
                        if any(k in l_low for k in ["salary", "salaire", "compensation"]):
                            await el.fill("65000")
                        else:
                            await el.fill("6")
                    elif "location" in nm or "location" in el_id or any(k in l_low for k in ["adresse", "address", "ville", "city", "location"]):
                        await el.fill(f"{self.candidate['city']}, France")
                        await asyncio.sleep(0.8)
                        opt = page.locator("[role='option']:visible, .pac-item:visible").first
                        if await opt.count() > 0:
                            await opt.click()
                    elif "linkedin" in l_low:
                        await el.fill(self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt"))
                    elif "github" in l_low or "portfolio" in l_low:
                        await el.fill(self.candidate.get("github", "https://github.com/xvimnt"))
                    elif any(k in l_low for k in ["date", "disponib", "start", "quand", "availability"]):
                        await el.fill("Part-time/contract immediately; full-time (CDI) from April 2027")
                    elif any(k in l_low for k in ["salaire", "salary", "rémunération", "compensation"]):
                        await el.fill("Open to discuss / market range for Senior Full-Stack & AI Engineer CDI")
                    elif any(k in l_low for k in ["year", "expérience", "experience"]):
                        await el.fill("6")
                    else:
                        await el.fill("Senior Full-Stack & AI Engineer with 6+ years of production experience (Python/FastAPI/Django, Node.js/NestJS, TypeScript/React/Next.js) and 1+ year shipping LLM systems (LangChain, conversational agents, structured JSON pipelines). Fluent in EN/FR/ES, based in Paris.")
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

            # 6b. Multi-location checkboxes (e.g. Paris)
            try:
                paris_cb = page.locator("input[name='candidate[location_ids][]']").filter(has=page.locator("xpath=..//*[contains(text(),'Paris')]")).first
                if await paris_cb.count() > 0 and not await paris_cb.is_checked():
                    await paris_cb.check(force=True)
            except Exception:
                pass

            # 7. Required consent checkbox cleanly (ensure checked before submit)
            try:
                consent_cb = page.locator("form#job-application-form input#candidate_consent_given, input#candidate_consent_given").first
                if await consent_cb.count() > 0:
                    await consent_cb.scroll_into_view_if_needed()
                    if not await consent_cb.is_checked():
                        await consent_cb.click(force=True)
                        await asyncio.sleep(0.3)
                    if not await consent_cb.is_checked():
                        await page.evaluate("""() => {
                            const cb = document.getElementById('candidate_consent_given');
                            if (cb && !cb.checked) {
                                cb.checked = true;
                                cb.dispatchEvent(new Event('input', { bubbles: true }));
                                cb.dispatchEvent(new Event('change', { bubbles: true }));
                            }
                        }""")
            except Exception:
                pass

            # Pre-submit CAPTCHA / Turnstile check
            has_captcha = await page.evaluate("""() => {
                const frames = Array.from(document.querySelectorAll("iframe[src*='hcaptcha' i], iframe[src*='recaptcha' i], iframe[src*='turnstile' i], iframe[src*='challenges.cloudflare.com' i]"));
                return frames.some(f => {
                    const r = f.getBoundingClientRect();
                    return r.width > 80 && r.height > 70 && f.offsetParent !== null;
                });
            }""")
            if has_captcha:
                return False, f"Teamtailor CAPTCHA challenge shown ({page.url})"

            # 8. Submit
            submit_btn = page.locator("form#job-application-form [type='submit'], input[type='submit'][name='commit'], button[type='submit']:has-text('Envoyer'), button:has-text('Envoyer ma candidature'), button[type='submit']:has-text('Submit')").first
            if await submit_btn.count() > 0 and await submit_btn.is_enabled():
                print(f"[{self.ats_name}] Submitting application form...", flush=True)
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()

                # Poll for confirmation / CAPTCHA / validation errors
                import re
                success_keywords = [
                    "verify your email", "check your email", "check your inbox", "confirm your email",
                    "application sent", "application submitted", "we have received your application",
                    "successfully submitted", "thanks for applying", "thank you for applying",
                    "merci pour votre candidature", "candidature envoyée", "bien reçue",
                    "candidature a bien été", "vérifiez votre adresse", "email_verification_needed",
                ]
                dup_markers = ("already applied", "déjà postulé", "already exists for this job", "avez déjà candidaté")
                errs = []
                for _ in range(10):
                    await asyncio.sleep(1.2)
                    has_captcha_after = await page.evaluate("""() => {
                        const frames = Array.from(document.querySelectorAll("iframe[src*='hcaptcha' i], iframe[src*='recaptcha' i], iframe[src*='turnstile' i], iframe[src*='challenges.cloudflare.com' i]"));
                        return frames.some(f => {
                            const r = f.getBoundingClientRect();
                            return r.width > 80 && r.height > 70 && f.offsetParent !== null;
                        });
                    }""")
                    if has_captcha_after:
                        return False, f"Teamtailor CAPTCHA challenge shown ({page.url})"
                    body_text = (await page.inner_text("body")).lower()
                    try:
                        raw_errs = await page.locator("[class*='error']:visible, [role='alert']:visible").all_inner_texts()
                        errs = [e.strip() for e in raw_errs if e.strip()]
                    except Exception:
                        errs = []
                    has_uuid_url = bool(re.search(r"/applications/[0-9a-f-]{16,}", page.url)) and "/applications/new" not in page.url
                    if any(k in body_text for k in dup_markers) or any(any(k in e.lower() for k in dup_markers) for e in errs):
                        return True, f"Already applied on Teamtailor ({page.url})"
                    if any(k in body_text for k in success_keywords) or "email_verification_needed" in page.url or (has_uuid_url and not errs):
                        return True, f"Application Submitted (Confirmation on {page.url})"
                if errs:
                    print(f"[{self.ats_name}] Validation errors: {errs[:5]}", flush=True)
                    return False, f"Teamtailor submit blocked: {'; '.join(errs[:3])}"

            return False, "Could not confirm submission on Teamtailor"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
