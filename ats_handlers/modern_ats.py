"""
Handlers for modern ATS platforms: Ashby (jobs.ashbyhq.com), Lever (jobs.lever.co), and Greenhouse (job-boards.greenhouse.io).
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class LeverHandler(BaseATSHandler):
    ats_name = "Lever"
    domains = ["jobs.lever.co", "lever.co"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "lever.co" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        if "/apply" not in url and "jobs.lever.co" in url:
            url = url.split("?")[0].rstrip("/") + "/apply"
        print(f"[{self.ats_name}] Loading Lever form: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3)

            # 1. Attach CV
            if self.cv_path.exists():
                file_inp = page.locator("input#resume-upload-input, input[name='resume'], input[type='file']").first
                if await file_inp.count() > 0:
                    await file_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(3)

            # 2. Fill standard Lever fields
            fields = [
                ("input[name='name']", f"{self.candidate['first_name']} {self.candidate['last_name']}"),
                ("input[name='email']", self.candidate["email"]),
                ("input[name='phone']", self.candidate["phone"]),
                ("input[name='org']", "ECE Paris"),
                ("input[name='urls[LinkedIn]'], input[name*='LinkedIn'], input[name*='linkedin'], input[placeholder*='linkedin.com']", "https://www.linkedin.com/in/xvimnt"),
                ("input[name='urls[GitHub]'], input[name*='GitHub'], input[name*='github'], input[placeholder*='github.com']", "https://github.com/xvimnt"),
                ("input[name='urls[Portfolio]'], input[name*='Portfolio'], input[name*='website']", "https://github.com/xvimnt"),
            ]
            for sel, val in fields:
                try:
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(val)
                except Exception:
                    pass

            # 2b. Location autocomplete (input#location-input)
            try:
                loc_inp = page.locator("input#location-input, input[name='location']").first
                if await loc_inp.count() > 0 and await loc_inp.is_visible():
                    if not (await loc_inp.input_value()).strip():
                        await loc_inp.fill("Paris, France")
                        await asyncio.sleep(1)
                        opt = page.locator(".location-dropdown li:visible, [role='option']:visible").first
                        if await opt.count() > 0:
                            await opt.click()
            except Exception:
                pass

            # 3. Custom inputs, textareas & required <select> dropdowns
            try:
                inps = page.locator("input[type='text']:visible, textarea:visible")
                cnt = await inps.count()
                for i in range(cnt):
                    el = inps.nth(i)
                    nm = (await el.get_attribute("name") or "").lower()
                    if nm in ["name", "email", "phone", "org", "location"] or "urls[" in nm:
                        continue
                    curr = await el.input_value()
                    if curr and len(curr.strip()) > 2:
                        continue
                    if nm == "comments" and cover_letter_text:
                        await el.fill(cover_letter_text)
                    else:
                        await el.fill("Disponible immédiatement pour un stage de 6 mois à temps plein (Ingénieur IA & Logiciel - ECE Paris).")
            except Exception:
                pass

            try:
                await page.evaluate("""() => {
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null) continue;
                        if (s.value && s.selectedIndex > 0) continue;
                        const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                        if (!opts.length) continue;
                        const qBox = s.closest('li, .application-question, div');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        const allText = opts.map(o => o.text.toLowerCase()).join(' ');
                        let pick = null;
                        if (allText.includes('final year') || allText.includes('stage de fin') || allText.includes('gap year')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('final year') || o.text.toLowerCase().includes('stage de fin')) || opts.find(o => o.text.toLowerCase().includes('gap year'));
                        } else if (allText.includes('january') || allText.includes('janvier')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('january') || o.text.toLowerCase().includes('janvier') || o.text.toLowerCase().includes('february'));
                        } else if (allText.includes('polytechnique') || allText.includes('centralesupélec')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('ece') || o.text.toLowerCase().includes('other') || o.text.toLowerCase().includes('autre'));
                        } else if (allText.includes('job board')) {
                            pick = opts.find(o => o.text.toLowerCase().includes('job board')) || opts.find(o => o.text.toLowerCase().includes('website'));
                        } else if (qText.includes('sponsor') || qText.includes('visa') || qText.includes('rqth') || qText.includes('disability')) {
                            pick = opts.find(o => o.text.toLowerCase() === 'no' || o.text.toLowerCase() === 'non');
                        } else {
                            pick = opts.find(o => o.text.toLowerCase() === 'yes' || o.text.toLowerCase() === 'oui');
                        }
                        s.value = (pick || opts[0]).value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }""")
            except Exception:
                pass

            # 4. Radio buttons & required/consent Checkboxes
            try:
                await page.evaluate("""() => {
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name));
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n);
                        if (!grp.some(r => r.checked) && grp.length > 0) {
                            const pref = grp.find(r => {
                                const t = (r.parentElement ? r.parentElement.innerText : '').toLowerCase();
                                return t.includes('french') || t.includes('english') || t.includes('oui') || t.includes('yes');
                            });
                            (pref || grp[0]).click();
                        }
                    }
                    const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
                    for (const cb of cbs) {
                        if (cb.offsetParent === null || cb.checked) continue;
                        const nm = (cb.name || '').toLowerCase();
                        const txt = (cb.closest('label, div')?.innerText || '').toLowerCase();
                        if (cb.required || nm.includes('consent') || txt.includes('consent') || txt.includes('privacy') || txt.includes('rgpd')) {
                            cb.click();
                        }
                    }
                }""")
            except Exception:
                pass

            await asyncio.sleep(1.5)
            submit_btn = page.locator("button#btn-submit, button[type='submit']:has-text('Submit'), button:has-text('Submit application')").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.click()
                await asyncio.sleep(6)
                txt = (await page.inner_text("body")).lower()
                if "application submitted" in txt or "thank you" in txt or "merci" in txt or "thanks" in page.url.lower():
                    return True, "Confirmed Lever submission"

            if await page.locator("iframe[src*='hcaptcha']:visible, iframe[src*='recaptcha']:visible, #hcaptchaResponseInput").count() > 0:
                return False, "Lever form requires manual Captcha completion"
            return False, "Lever form requires Captcha or manual click"
        except Exception as e:
            return False, str(e)


class AshbyHandler(BaseATSHandler):
    ats_name = "Ashby"
    domains = ["jobs.ashbyhq.com", "ashbyhq.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "ashbyhq.com" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        if "/application" not in url and "jobs.ashbyhq.com" in url:
            base, *qs = url.split("?")
            url = base.rstrip("/") + "/application" + ("?" + qs[0] if qs else "")
        print(f"[{self.ats_name}] Loading Ashby form: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3.5)

            # 1. Upload CV specifically to input#_systemfield_resume (plus any cover letter file input if required)
            if self.cv_path.exists():
                res_inp = page.locator("input#_systemfield_resume").first
                if await res_inp.count() > 0:
                    await res_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded to #_systemfield_resume", flush=True)
                    await asyncio.sleep(3)
                else:
                    file_inputs = page.locator("input[type='file']")
                    if await file_inputs.count() > 0:
                        await file_inputs.last.set_input_files(str(self.cv_path))
                        await asyncio.sleep(3)

            # 2. Fill text inputs by label / name / placeholder
            inps = page.locator("input[type='text']:visible, input[type='email']:visible, input[type='tel']:visible, textarea:visible")
            cnt = await inps.count()
            for i in range(cnt):
                el = inps.nth(i)
                val = await el.input_value()
                if val and len(val.strip()) > 1:
                    continue
                lbl = await el.evaluate("""e => {
                    if (e.labels && e.labels[0]) return e.labels[0].innerText;
                    const p = e.closest('div[class*="field"], div[class*="Entry"], label');
                    return p ? p.innerText : (e.placeholder || e.name || '');
                }""")
                l_low = (lbl or "").lower()
                if "first name" in l_low or "prénom" in l_low:
                    await el.fill(self.candidate["first_name"])
                elif ("last name" in l_low or "nom" in l_low) and "prénom" not in l_low and "full" not in l_low:
                    await el.fill(self.candidate["last_name"])
                elif "name" in l_low or "nom complet" in l_low:
                    await el.fill(f"{self.candidate['first_name']} {self.candidate['last_name']}")
                elif "email" in l_low or "e-mail" in l_low:
                    await el.fill(self.candidate["email"])
                elif "phone" in l_low or "téléphone" in l_low or "mobile" in l_low or "numéro" in l_low:
                    await el.fill(self.candidate["phone"])
                elif "linkedin" in l_low:
                    await el.fill("https://www.linkedin.com/in/xvimnt")
                elif "github" in l_low or "website" in l_low or "portfolio" in l_low:
                    await el.fill("https://github.com/xvimnt")
                elif "location" in l_low or "city" in l_low or "ville" in l_low:
                    await el.fill("Paris, France")
                    await asyncio.sleep(0.8)
                    opt = page.locator("[role='option']").first
                    if await opt.count() > 0 and await opt.is_visible():
                        await opt.click()
                elif "school" in l_low or "university" in l_low or "école" in l_low:
                    await el.fill("ECE Paris")
                elif "langue" in l_low or "language" in l_low:
                    await el.fill("Espagnol (C2 - Langue maternelle), Français (C1), Anglais (C1)")
                elif "date" in l_low or "start" in l_low or "disponib" in l_low or "when" in l_low:
                    await el.fill("Immediately / ASAP (6 months)")
                else:
                    await el.fill("Ingénieur IA & Logiciel (ECE Paris / Bac+3) avec 6+ ans d'expérience en développement Python, FastAPI, LLM/RAG et agents autonomes.")

            # 3. Handle Ashby Yes/No buttons (question-aware), <select>, radio groups, and consent checkboxes
            try:
                await page.evaluate("""() => {
                    const negKeywords = ['rqth', 'disability', 'handicap', 'sponsorship', 'visa'];
                    const btns = Array.from(document.querySelectorAll("button"));
                    for (const b of btns) {
                        const t = (b.innerText || '').trim().toUpperCase();
                        if (t !== 'YES' && t !== 'OUI' && t !== 'NO' && t !== 'NON') continue;
                        const qBox = b.closest('div[class*="field"], div[class*="Entry"], fieldset');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        const wantNo = negKeywords.some(k => qText.includes(k));
                        if ((wantNo && (t === 'NO' || t === 'NON')) || (!wantNo && (t === 'YES' || t === 'OUI'))) {
                            b.click();
                        }
                    }
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null || (s.value && s.selectedIndex > 0)) continue;
                        const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                        if (!opts.length) continue;
                        s.value = opts[0].value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name));
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n);
                        if (!grp.some(r => r.checked) && grp.length > 0) {
                            const qBox = grp[0].closest('div[class*="field"], div[class*="Entry"], fieldset');
                            const qText = (qBox ? qBox.innerText : '').toLowerCase();
                            const wantNo = negKeywords.some(k => qText.includes(k));
                            const best = grp.find(r => {
                                const txt = (r.labels && r.labels[0] ? r.labels[0].innerText : '').toLowerCase();
                                if (wantNo) return txt.includes('no') || txt.includes('non') || txt.includes('do not');
                                return txt.includes('6 mois') || txt.includes('fin d') || txt.includes('c1') || txt.includes('c2') || txt.includes('yes') || txt.includes('oui');
                            }) || grp[0];
                            best.click();
                        }
                    }
                    const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
                    for (const cb of cbs) {
                        if (cb.offsetParent !== null && !cb.checked) {
                            cb.click();
                        }
                    }
                }""")
            except Exception:
                pass

            await asyncio.sleep(1.5)
            submit_btn = page.locator("button:has-text('SUBMIT APPLICATION'), button:has-text('Submit Application'), button:has-text('Envoyer')").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()
                await asyncio.sleep(7)
                txt = (await page.inner_text("body")).lower()
                if any(k in txt for k in ["application submitted", "thank you for applying", "thanks for applying", "we have received your application", "votre candidature", "merci"]):
                    return True, "Confirmed Ashby submission"

            return False, "Ashby form requires manual review or Captcha"
        except Exception as e:
            return False, str(e)


class GreenhouseHandler(BaseATSHandler):
    ats_name = "Greenhouse"
    domains = ["job-boards.greenhouse.io", "boards.greenhouse.io", "greenhouse.io"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "greenhouse.io" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading Greenhouse form: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3)

            # 1. Fill standard Greenhouse fields
            fields = [
                ("input#first_name, input[name*='first_name']", self.candidate["first_name"]),
                ("input#last_name, input[name*='last_name']", self.candidate["last_name"]),
                ("input#email, input[name*='email']", self.candidate["email"]),
                ("input#phone, input[name*='phone']", self.candidate["phone"]),
            ]
            for sel, val in fields:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(val)

            # 2. Upload CV
            if self.cv_path.exists():
                file_inp = page.locator("input[type='file']").first
                if await file_inp.count() > 0:
                    await file_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(2.5)

            # 3. Fill custom questions
            inps = page.locator("input[type='text']:visible, textarea:visible")
            cnt = await inps.count()
            for i in range(cnt):
                el = inps.nth(i)
                el_id = (await el.get_attribute("id") or "").lower()
                if el_id in ["first_name", "last_name", "email", "phone"]:
                    continue
                val = await el.input_value()
                if val and len(val.strip()) > 1:
                    continue
                lbl = await el.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : e.closest('div')?.innerText || '')")
                l_low = (lbl or "").lower()
                if "linkedin" in l_low:
                    await el.fill("https://www.linkedin.com/in/xvimnt")
                elif "github" in l_low or "website" in l_low or "portfolio" in l_low:
                    await el.fill("https://github.com/xvimnt")
                else:
                    await el.fill("Ingénieur IA & Logiciel (ECE Paris) disponible immédiatement pour 6 mois.")

            # 4. Comboboxes (React-Select in Greenhouse)
            try:
                combos = page.locator("input.select__input")
                c_cnt = await combos.count()
                for i in range(c_cnt):
                    cb = combos.nth(i)
                    if await cb.is_visible():
                        await cb.click()
                        await asyncio.sleep(0.5)
                        opt = page.locator("[class*='select__option']").first
                        if await opt.count() > 0 and await opt.is_visible():
                            await opt.click()
                            await asyncio.sleep(0.4)
            except Exception:
                pass

            await asyncio.sleep(1.5)
            submit_btn = page.locator("button[type='submit'], input#submit_app").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.click()
                await asyncio.sleep(6)
                txt = (await page.inner_text("body")).lower()
                if "thank you for applying" in txt or "application has been submitted" in txt or "confirmation" in page.url.lower():
                    return True, "Confirmed Greenhouse submission"

            return False, "Greenhouse requires security verification code or Captcha"
        except Exception as e:
            return False, str(e)
