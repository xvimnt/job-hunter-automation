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
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            if resp and resp.status == 404:
                return False, "Lever job closed (404)"
            await asyncio.sleep(3)

            body_init = (await page.locator("body").inner_text()).lower()
            if any(
                m in body_init
                for m in (
                    "posting has been closed",
                    "sorry, we couldn't find anything here",
                    "this job is no longer available",
                    "page not found",
                )
            ):
                return False, "Lever job closed"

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
                ("input[name='urls[Portfolio]'], input[name='urls[Other]'], input[name*='Portfolio'], input[name*='website']", "https://github.com/xvimnt"),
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

            # 3. Custom inputs (text, number, date, url), textareas & required <select> dropdowns
            try:
                inps = page.locator("input[type='text']:visible, input[type='number']:visible, input[type='date']:visible, input[type='url']:visible, textarea:visible")
                cnt = await inps.count()
                for i in range(cnt):
                    el = inps.nth(i)
                    nm = (await el.get_attribute("name") or "").lower()
                    tp = (await el.get_attribute("type") or "text").lower()
                    if nm in ["name", "email", "phone", "org", "location"] or "urls[" in nm:
                        continue
                    curr = await el.input_value()
                    if curr and len(curr.strip()) > 0:
                        continue
                    lbl = await el.evaluate("e => (e.closest('li, .application-question, div')?.innerText || '').toLowerCase()")
                    if nm == "comments" and cover_letter_text:
                        await el.fill(cover_letter_text)
                    elif tp == "number":
                        if any(k in lbl for k in ("salary", "salaire", "remun", "rémun")):
                            await el.fill("1800")
                        elif any(k in lbl for k in ("year", "année", "grad")):
                            await el.fill("2027")
                        else:
                            await el.fill("2")
                    elif tp == "date":
                        await el.fill("2027-01-04")
                    elif tp == "url":
                        await el.fill("https://www.linkedin.com/in/xvimnt" if "linkedin" in lbl else "https://github.com/xvimnt")
                    else:
                        await el.fill("Disponible à partir de janvier 2027 pour un stage de fin d'études de 6 mois à temps plein (ECE Paris, Ingénierie IA & Logiciel).")
            except Exception:
                pass

            try:
                await page.evaluate("""() => {
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null) continue;
                        const validOpts = Array.from(s.options).filter(o => {
                            if (!o.value || o.disabled) return false;
                            const t = o.text.trim().toLowerCase();
                            if (!t || t.startsWith('select') || t.startsWith('sélectionne') || t.startsWith('choose') || t === 'année' || t === 'year' || t.startsWith('---')) {
                                return false;
                            }
                            return true;
                        });
                        if (!validOpts.length) continue;
                        const curOpt = s.options[s.selectedIndex];
                        const curTxt = curOpt ? curOpt.text.trim().toLowerCase() : '';
                        const curPlaceholder = !s.value || !curTxt || curTxt.startsWith('select') || curTxt.startsWith('sélectionne') || curTxt.startsWith('choose') || curTxt === 'année' || curTxt === 'year';
                        if (!curPlaceholder) continue;

                        const qBox = s.closest('li, .application-question, div');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        const allText = validOpts.map(o => o.text.toLowerCase()).join(' ');
                        let pick = null;
                        if (validOpts.some(o => o.text.trim() === '2026') && validOpts.some(o => o.text.trim() === '2027')) {
                            pick = validOpts.find(o => o.text.trim() === '2027');
                        } else if (allText.includes('final year') || allText.includes('stage de fin') || allText.includes('gap year')) {
                            pick = validOpts.find(o => o.text.toLowerCase().includes('stage de fin') || o.text.toLowerCase().includes('final year')) || validOpts.find(o => o.text.toLowerCase().includes('gap year'));
                        } else if (allText.includes('january') || allText.includes('janvier')) {
                            pick = validOpts.find(o => ['january', 'janvier', 'february', 'février'].some(m => o.text.toLowerCase().includes(m)));
                        } else if (allText.includes('polytechnique') || allText.includes('centralesupélec')) {
                            pick = validOpts.find(o => o.text.toLowerCase().includes('ece')) || validOpts.find(o => o.text.toLowerCase().includes('autre école') || o.text.toLowerCase().includes('other') || o.text.toLowerCase().includes('autre'));
                        } else if (allText.includes('courant') || allText.includes('fluent') || allText.includes('c1')) {
                            pick = validOpts.find(o => ['courant', 'fluent', 'c1', 'bilingue'].some(k => o.text.toLowerCase().includes(k)));
                        } else if (allText.includes('job board')) {
                            pick = validOpts.find(o => o.text.toLowerCase().includes('job board') || o.text.toLowerCase().includes('welcome')) || validOpts.find(o => o.text.toLowerCase().includes('website'));
                        } else if (qText.includes('sponsor') || qText.includes('visa') || qText.includes('rqth') || qText.includes('disability')) {
                            pick = validOpts.find(o => o.text.trim().toLowerCase() === 'no' || o.text.trim().toLowerCase() === 'non');
                        } else {
                            pick = validOpts.find(o => o.text.trim().toLowerCase() === 'yes' || o.text.trim().toLowerCase() === 'oui');
                        }
                        s.value = (pick || validOpts[0]).value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }""")
            except Exception:
                pass

            # 4. Radio buttons & required/consent Checkboxes (handle grouped cards checkboxes cleanly)
            try:
                await page.evaluate("""() => {
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const rNames = new Set(radios.map(r => r.name || r.id));
                    for (const n of rNames) {
                        const grp = radios.filter(r => (r.name || r.id) === n);
                        if (!grp.some(r => r.checked) && grp.length > 0) {
                            const pref = grp.find(r => {
                                const t = (r.parentElement ? r.parentElement.innerText : '').toLowerCase();
                                return t.includes('french') || t.includes('english') || t.includes('oui') || t.includes('yes');
                            });
                            (pref || grp[0]).click();
                        }
                    }

                    const cbs = Array.from(document.querySelectorAll("input[type='checkbox']")).filter(cb => cb.offsetParent !== null);
                    const cbGroups = new Map();
                    for (const cb of cbs) {
                        const key = cb.name || cb.id || String(Math.random());
                        if (!cbGroups.has(key)) cbGroups.set(key, []);
                        cbGroups.get(key).push(cb);
                    }
                    const prefs = ['welcome to the jungle', 'wttj', 'linkedin', 'réseaux sociaux', 'job board', 'français', 'french', 'english', 'oui', 'yes'];
                    for (const [key, grp] of cbGroups.entries()) {
                        if (grp.length > 1) {
                            if (grp.some(c => c.checked)) continue;
                            const isReq = grp.some(c => c.required || (c.closest('li.application-question, .application-question')?.innerText || '').includes('*') || (c.closest('li.application-question, .application-question')?.innerText || '').includes('✱'));
                            if (!isReq) continue;
                            let pick = null;
                            for (const kw of prefs) {
                                pick = grp.find(c => (c.closest('label, li, div')?.innerText || '').toLowerCase().includes(kw));
                                if (pick) break;
                            }
                            (pick || grp[0]).click();
                        } else {
                            const cb = grp[0];
                            if (cb.checked) continue;
                            const nm = (cb.name || '').toLowerCase();
                            const txt = (cb.closest('label, div')?.innerText || '').toLowerCase();
                            if (cb.required || (!nm.includes('marketing') && (nm.includes('consent') || txt.includes('consent') || txt.includes('privacy') || txt.includes('rgpd')))) {
                                cb.click();
                            }
                        }
                    }
                }""")
            except Exception:
                pass

            await asyncio.sleep(1.5)
            submit_btn = page.locator("button#btn-submit, button[type='submit']:visible").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.click()
                for _ in range(4):
                    await asyncio.sleep(2)
                    txt = (await page.inner_text("body")).lower()
                    if (
                        "/thanks" in page.url.lower()
                        or any(
                            m in txt
                            for m in (
                                "application submitted",
                                "thank you for applying",
                                "merci pour votre candidature",
                                "candidature envoyée",
                                "nous avons bien reçu",
                            )
                        )
                    ):
                        return True, f"Confirmed Lever submission ({page.url})"

                    # Detect visible CAPTCHA challenge iframe without touching it
                    has_vis_cap = await page.evaluate("""() => {
                        const ifs = Array.from(document.querySelectorAll("iframe[src*='hcaptcha' i], iframe[src*='recaptcha' i], iframe[title*='challenge' i]"));
                        return ifs.some(f => {
                            const r = f.getBoundingClientRect();
                            return r.width > 100 && r.height > 100;
                        });
                    }""")
                    if has_vis_cap:
                        return False, "Lever hCaptcha challenge shown"

            err_info = await page.evaluate("""() => {
                const errs = Array.from(document.querySelectorAll(".error-message, .application-error"))
                    .filter(e => e.offsetParent !== null && (e.innerText || '').trim())
                    .map(e => e.innerText.trim().slice(0, 80));
                const invalids = Array.from(document.querySelectorAll("input:invalid, select:invalid, textarea:invalid"))
                    .map(e => (e.name || e.id || e.tagName));
                return { errs: errs.slice(0, 5), invalids: invalids.slice(0, 8) };
            }""")
            return False, f"Lever submit blocked: {err_info}"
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
                if any(k in txt for k in ["application submitted", "thank you for applying", "thanks for applying", "we have received your application", "we've received your application", "received your application", "your application has been", "votre candidature", "merci"]):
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

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ("no longer open", "no longer available", "job you are looking for", "sorry, we couldn't find")):
                return False, "Greenhouse job closed"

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
