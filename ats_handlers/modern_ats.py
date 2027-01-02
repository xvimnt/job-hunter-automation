"""
Handlers for modern ATS platforms: Ashby (jobs.ashbyhq.com), Lever (jobs.lever.co), and Greenhouse (job-boards.greenhouse.io).
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class LeverHandler(BaseATSHandler):
    ats_name = "Lever"
    domains = ["jobs.lever.co", "jobs.eu.lever.co", "lever.co"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "lever.co" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        if "/apply" not in url and "lever.co" in url:
            base, *qs = url.split("?", 1)
            url = base.rstrip("/") + "/apply" + ("?" + qs[0] if qs else "")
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
                ("input[name='org']", self.candidate.get("company") or "Ufinet / Pavus AI"),
                ("input[name='urls[LinkedIn]'], input[name*='LinkedIn'], input[name*='linkedin'], input[placeholder*='linkedin.com']", self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt")),
                ("input[name='urls[GitHub]'], input[name*='GitHub'], input[name*='github'], input[placeholder*='github.com']", self.candidate.get("github", "https://github.com/xvimnt")),
                ("input[name='urls[Portfolio]'], input[name='urls[Other]'], input[name*='Portfolio'], input[name*='website']", self.candidate.get("portfolio", "https://xvimnt.ai.studio")),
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
                    lbl = await el.evaluate("e => (e.closest('li.application-question, .application-question, li')?.innerText || '').toLowerCase()")
                    if nm == "comments" and cover_letter_text:
                        await el.fill(cover_letter_text)
                    elif tp == "number":
                        if any(k in lbl for k in ("salary", "salaire", "salarial", "prétention", "pretention", "remun", "rémun", "comp")):
                            await el.fill("58000")
                        elif any(k in lbl for k in ("year", "année", "grad")):
                            await el.fill("6" if "exper" in lbl else "2027")
                        else:
                            await el.fill("6")
                    elif tp == "date":
                        await el.fill("2027-04-01")
                    elif tp == "url":
                        if "linkedin" in lbl:
                            await el.fill(self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt"))
                        elif "github" in lbl:
                            await el.fill(self.candidate.get("github", "https://github.com/xvimnt"))
                        elif "twitter" in lbl or "x url" in lbl or "other url" in lbl:
                            continue
                        elif "portfolio" in lbl or "website" in lbl:
                            await el.fill(self.candidate.get("portfolio", "https://xvimnt.ai.studio"))
                        else:
                            print(f"  [Lever] Skipping unmatched URL field: {lbl[:80]!r}", flush=True)
                    elif any(k in lbl for k in ("twitter", "x url", "other url", "pronoun")):
                        continue
                    elif any(k in lbl for k in ("current company", "employer", "entreprise", "organization")):
                        await el.fill(self.candidate.get("company") or "Ufinet / Pavus AI")
                    elif any(k in lbl for k in ("salary", "salaire", "salarial", "prétention", "pretention", "compensation", "rémun", "remun")):
                        await el.fill("54,000 - 62,000 EUR/year (58k-68k for AI/LLM roles, open to discuss)")
                    elif any(k in lbl for k in ("relocate", "located in", "where are you based", "city", "location", "based in")):
                        await el.fill("Paris, France (already based locally)")
                    elif any(k in lbl for k in ("start date", "availability", "disponib", "notice", "when can you start")):
                        await el.fill("Part-time immediately; full-time (CDI) from April 2027")
                    elif "linkedin" in lbl:
                        await el.fill(self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt"))
                    elif "github" in lbl:
                        await el.fill(self.candidate.get("github", "https://github.com/xvimnt"))
                    elif "portfolio" in lbl or "website" in lbl:
                        await el.fill(self.candidate.get("portfolio", "https://xvimnt.ai.studio"))
                    elif any(k in lbl for k in ("why", "motivation", "cover letter", "interested", "anything else", "additional")):
                        if cover_letter_text and await el.evaluate("e => e.tagName === 'TEXTAREA'"):
                            await el.fill(cover_letter_text[:1500])
                        else:
                            print(f"  [Lever] Skipping open-ended field (no cover letter / non-textarea): {lbl[:80]!r}", flush=True)
                    else:
                        # NEVER dump a canned bio into an unknown field!
                        print(f"  [Lever] Skipping unmatched text field: {lbl[:80]!r}", flush=True)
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

                        const qBox = s.closest('li.application-question, .application-question, li');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        const allText = validOpts.map(o => o.text.toLowerCase()).join(' ');
                        let pick = null;
                        if (validOpts.some(o => o.text.trim() === '2026') && validOpts.some(o => o.text.trim() === '2027')) {
                            pick = validOpts.find(o => o.text.trim() === '2027');
                        } else if (allText.includes('polytechnique') || allText.includes('centralesupélec')) {
                            pick = validOpts.find(o => o.text.toLowerCase().includes('ece')) || validOpts.find(o => o.text.toLowerCase().includes('autre école') || o.text.toLowerCase().includes('other') || o.text.toLowerCase().includes('autre'));
                        } else if (allText.includes('courant') || allText.includes('fluent') || allText.includes('c1')) {
                            pick = validOpts.find(o => ['courant', 'fluent', 'c1', 'bilingue'].some(k => o.text.toLowerCase().includes(k)));
                        } else if (allText.includes('job board')) {
                            pick = validOpts.find(o => o.text.toLowerCase().includes('job board') || o.text.toLowerCase().includes('welcome')) || validOpts.find(o => o.text.toLowerCase().includes('website'));
                        } else if (qText.includes('gender') || qText.includes('genre') || qText.includes('sexe') || qText.includes('pronoun')) {
                            pick = validOpts.find(o => {
                                const ot = o.text.trim().toLowerCase();
                                return ot === 'male' || ot === 'man' || ot === 'homme' || ot === 'masculin' || ot.includes('he/him') || ot.includes('he/his');
                            });
                        } else if (qText.includes('arabic') || qText.includes('arabe') || qText.includes('dutch') || qText.includes('nederlands') || qText.includes('german') || qText.includes('deutsch') || qText.includes('italian') || qText.includes('chinese') || qText.includes('mandarin') || qText.includes('japanese') || qText.includes('russian')) {
                            pick = validOpts.find(o => ['no', 'non', 'none', 'aucun'].includes(o.text.trim().toLowerCase()));
                        } else if (qText.includes('amsterdam') || qText.includes('netherlands') || qText.includes('london') || qText.includes('berlin') || qText.includes('munich') || qText.includes('zurich')) {
                            pick = validOpts.find(o => ['no', 'non'].includes(o.text.trim().toLowerCase()));
                        } else if (qText.includes('rqth') || qText.includes('disability')) {
                            pick = validOpts.find(o => o.text.trim().toLowerCase() === 'no' || o.text.trim().toLowerCase() === 'non');
                        } else if (qText.includes('sponsor') || qText.includes('sponsord') || qText.includes('require a visa') || qText.includes('need a visa')) {
                            // Do NOT default visa/sponsorship to "No" (user is on a student visa)
                            pick = null;
                        } else if (qText.includes('paris') || qText.includes('france') || qText.includes('english') || qText.includes('anglais') || qText.includes('french') || qText.includes('français') || qText.includes('spanish') || qText.includes('espagnol')) {
                            pick = validOpts.find(o => o.text.trim().toLowerCase() === 'yes' || o.text.trim().toLowerCase() === 'oui');
                        }
                        if (pick) {
                            s.value = pick.value;
                            s.dispatchEvent(new Event('change', { bubbles: true }));
                        }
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
                            const qBox = grp[0].closest('li.application-question, .application-question, fieldset');
                            const qText = (qBox ? qBox.innerText : '').toLowerCase();
                            const rLabel = (r) => (r.labels && r.labels[0] ? r.labels[0].innerText : (r.parentElement ? r.parentElement.innerText : '')).trim().toLowerCase();
                            let pref = null;
                            if (qText.includes('gender') || qText.includes('genre') || qText.includes('sexe') || qText.includes('pronoun')) {
                                pref = grp.find(r => {
                                    const t = rLabel(r);
                                    return t === 'man' || t === 'male' || t === 'homme' || t === 'masculin' || t.includes('he/him') || t.includes('he/his');
                                });
                            } else if (qText.includes('arabic') || qText.includes('arabe') || qText.includes('dutch') || qText.includes('nederlands') || qText.includes('german') || qText.includes('deutsch') || qText.includes('italian')) {
                                pref = grp.find(r => ['no', 'non'].includes(rLabel(r)) || rLabel(r).startsWith('no -'));
                            } else if (qText.includes('amsterdam') || qText.includes('netherlands')) {
                                pref = grp.find(r => ['no', 'non'].includes(rLabel(r)) || rLabel(r).startsWith('no -'));
                            } else if (qText.includes('member state of the european union') || qText.includes('ressortissant d') || qText.includes('ue/eee') || qText.includes('eu/eea')) {
                                pref = grp.find(r => ['no', 'non'].includes(rLabel(r)) || rLabel(r).startsWith('no -') || rLabel(r).startsWith('non '));
                            } else if (qText.includes('valid work authorization') || qText.includes('autorisation de travail')) {
                                pref = grp.find(r => rLabel(r).startsWith('yes i have a valid') || rLabel(r).includes('valid work authorization') || ['yes', 'oui'].includes(rLabel(r)));
                            } else if (qText.includes('autorisé') || qText.includes('authorized') || qText.includes('basé') || qText.includes('paris') || qText.includes('france') || qText.includes('couramment') || qText.includes('fluent') || qText.includes('5 ans') || qText.includes('product engineer') || qText.includes('llm-based') || qText.includes('shipped an llm') || qText.includes('work authorization')) {
                                pref = grp.find(r => ['yes', 'oui'].includes(rLabel(r)) || rLabel(r).startsWith('yes,') || rLabel(r).startsWith('oui,') || rLabel(r).startsWith('yes -'));
                            } else {
                                pref = grp.find(r => {
                                    const t = rLabel(r);
                                    return t === 'french' || t === 'français' || t === 'english' || t === 'anglais' || t === 'spanish' || t === 'espagnol' || t === 'paris' || t.startsWith('c1');
                                });
                            }
                            if (pref) pref.click();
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
                                "your application was already submitted",
                                "already submitted",
                                "we received your previous application",
                                "thank you for applying",
                                "merci pour votre candidature",
                                "candidature envoyée",
                                "nous avons bien reçu",
                            )
                        )
                    ):
                        return True, f"Confirmed Lever submission ({page.url})"

                    # Detect visible CAPTCHA challenge iframe (including position:fixed overlays where offsetParent is null) without touching it
                    has_vis_cap = await page.evaluate("""() => {
                        const ifs = Array.from(document.querySelectorAll("iframe[src*='hcaptcha' i], iframe[src*='recaptcha' i], iframe[src*='challenges.cloudflare.com' i], iframe[title*='challenge' i]"));
                        return ifs.some(f => {
                            const r = f.getBoundingClientRect();
                            const cs = getComputedStyle(f);
                            return r.width > 80 && r.height > 60 && cs.display !== 'none' && cs.visibility === 'visible' && parseFloat(cs.opacity || '1') > 0;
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
        u_low = url.lower()
        return any(d in domain for d in self.domains) or "ashbyhq.com" in u_low or "ashby_jid=" in u_low

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        import urllib.parse as _up
        url = job.get("apply_url") or job.get("url")
        parsed = _up.urlsplit(url)
        qs = _up.parse_qs(parsed.query)
        # Resolve known custom wrapper domains carrying ashby_jid (e.g. Doctolib)
        if "doctolib.com" in parsed.netloc.lower() and qs.get("ashby_jid"):
            jid = qs["ashby_jid"][0]
            url = f"https://jobs.ashbyhq.com/doctolib/{jid}/application"
            parsed = _up.urlsplit(url)
        elif "jobs.ashbyhq.com" in parsed.netloc.lower() and "/application" not in parsed.path:
            new_path = parsed.path.rstrip("/") + "/application"
            url = _up.urlunsplit((parsed.scheme, parsed.netloc, new_path, parsed.query, parsed.fragment))
        print(f"[{self.ats_name}] Loading Ashby form: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            if resp and resp.status == 404:
                return False, "Ashby job closed (404)"
            try:
                await page.locator("input#_systemfield_resume, input#_systemfield_name, form, button:has-text('Apply for this job'), iframe[src*='jobs.ashbyhq.com']").first.wait_for(state="attached", timeout=10000)
            except Exception:
                await asyncio.sleep(3)

            # Unwrap embedded Ashby iframe (e.g. www.pelico.ai/careers?ashby_jid=...)
            if "jobs.ashbyhq.com" not in page.url.lower():
                ash_iframe = page.locator("iframe[src*='jobs.ashbyhq.com']").first
                if await ash_iframe.count() > 0:
                    src = await ash_iframe.get_attribute("src")
                    if src:
                        sp = _up.urlsplit(src)
                        new_q = "&".join(kv for kv in sp.query.split("&") if kv and not kv.lower().startswith("embed="))
                        new_p = sp.path.rstrip("/") + ("/application" if "/application" not in sp.path else "")
                        target = _up.urlunsplit((sp.scheme, sp.netloc, new_p, new_q, ""))
                        print(f"  [{self.ats_name}] Unwrapped embedded Ashby iframe -> {target}", flush=True)
                        await page.goto(target, wait_until="domcontentloaded", timeout=40000)
                        await asyncio.sleep(2.5)

            body_init = (await page.locator("body").inner_text()).lower()
            if any(m in body_init for m in ("job not found", "no longer active", "this position has been closed", "page not found")):
                return False, "Ashby job closed"
            if any(m in body_init for m in ("your application was successfully submitted", "your application has been submitted", "application submitted", "successfully submitted")):
                return True, "Confirmed Ashby submission (already submitted)"

            # Click "Apply for this job" if on description view (e.g. custom domain embed)
            apply_tab = page.locator("a[href*='/application']:visible, button:has-text('Apply for this job'):visible, button:has-text('Apply now'):visible").first
            if await page.locator("input#_systemfield_resume, input#_systemfield_email").count() == 0 and await apply_tab.count() > 0:
                await apply_tab.click()
                await asyncio.sleep(2.5)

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

            # 2a. Handle Ashby searchable comboboxes BEFORE plain text inputs
            combos = page.locator("input[role='combobox']:visible, input[placeholder='Start typing...']:visible")
            cb_cnt = await combos.count()
            for i in range(cb_cnt):
                try:
                    cb = combos.nth(i)
                    if (await cb.input_value()).strip():
                        continue
                    box_txt = await cb.evaluate("""e => {
                        const p = e.closest('div[class*="field"], div[class*="Entry"], fieldset') || e.parentElement?.parentElement?.parentElement;
                        return (p ? p.innerText : (e.getAttribute('aria-label') || '')).toLowerCase();
                    }""")
                    queries = []
                    if "pronoun" in box_txt or "pronom" in box_txt:
                        queries = ["He/Him", "He/His", "He", "Male"]
                    elif any(k in box_txt for k in ("location", "located", "city", "ville", "office")):
                        queries = ["Paris", "France"]
                    elif any(k in box_txt for k in ("country", "pays")):
                        queries = ["France"]
                    elif any(k in box_txt for k in ("hear", "source", "connu")):
                        queries = ["LinkedIn", "Welcome to the Jungle", "Job board", "Other"]
                    elif any(k in box_txt for k in ("school", "university", "école", "ecole")):
                        queries = ["ECE", "Other"]
                    elif any(k in box_txt for k in ("degree", "diplôme", "diploma")):
                        queries = ["Bachelor", "Master"]
                    elif any(k in box_txt for k in ("french", "english", "language", "proficiency")):
                        queries = ["C1", "Fluent", "Professional", "B2"]

                    for q in queries:
                        await cb.click()
                        await cb.fill(q)
                        await asyncio.sleep(0.8)
                        opts = page.locator("[role='option']:visible")
                        if await opts.count() > 0:
                            await opts.first.click()
                            await asyncio.sleep(0.4)
                            break
                except Exception:
                    continue

            # 2b. Fill text/number inputs by label / name / placeholder (skipping comboboxes)
            inps = page.locator("input[type='text']:visible, input[type='email']:visible, input[type='tel']:visible, input[type='number']:visible, input[type='url']:visible, textarea:visible")
            cnt = await inps.count()
            for i in range(cnt):
                el = inps.nth(i)
                role = (await el.get_attribute("role") or "").lower()
                ph = (await el.get_attribute("placeholder") or "").lower()
                el_type = (await el.get_attribute("type") or "text").lower()
                el_cls = (await el.get_attribute("class") or "").lower()
                if role == "combobox" or "start typing" in ph:
                    continue
                val = await el.input_value()
                if val and len(val.strip()) > 1:
                    continue
                is_datepicker = (
                    "ashby-application-form-input-date" in el_cls
                    or "pick date" in ph
                    or await el.evaluate("e => !!e.closest('.react-datepicker__input-container')")
                )
                if is_datepicker:
                    await el.click()
                    await el.fill("04/01/2027")
                    await el.press("Enter")
                    await el.press("Tab")
                    await asyncio.sleep(0.3)
                    if not (await el.input_value()).strip():
                        await el.click()
                        await asyncio.sleep(0.3)
                        day = page.locator(".react-datepicker__day:not(.react-datepicker__day--disabled):not(.react-datepicker__day--outside-month):visible").last
                        if await day.count() > 0:
                            await day.click()
                            await asyncio.sleep(0.2)
                    continue
                is_req = await el.evaluate("""e => {
                    if (e.required || e.getAttribute('aria-required') === 'true') return true;
                    const p = e.closest('div[class*="field"], div[class*="Entry"], fieldset');
                    const lbl = p ? (p.querySelector('label')?.innerText || '') : '';
                    return lbl.includes('*');
                }""")
                lbl = await el.evaluate("""e => {
                    if (e.labels && e.labels[0]) return e.labels[0].innerText;
                    const p = e.closest('div[class*="field"], div[class*="Entry"], label');
                    return p ? p.innerText : (e.placeholder || e.name || '');
                }""")
                l_low = (lbl or "").lower()
                if "nom complet" in l_low or "full name" in l_low:
                    await el.fill(f"{self.candidate['first_name']} {self.candidate['last_name']}")
                elif "first name" in l_low or "prénom" in l_low:
                    await el.fill(self.candidate["first_name"])
                elif ("last name" in l_low or "nom" in l_low) and "prénom" not in l_low and "company" not in l_low and "école" not in l_low:
                    await el.fill(self.candidate["last_name"])
                elif "name" in l_low and not any(k in l_low for k in ("company", "school", "university", "project", "user")):
                    await el.fill(f"{self.candidate['first_name']} {self.candidate['last_name']}")
                elif "email" in l_low or "e-mail" in l_low:
                    await el.fill(self.candidate["email"])
                elif "phone" in l_low or "téléphone" in l_low or "mobile" in l_low or "numéro" in l_low:
                    if el_type == "number":
                        await el.fill("".join(ch for ch in self.candidate["phone"] if ch.isdigit()))
                    else:
                        await el.fill(self.candidate["phone"])
                elif el_type == "number":
                    if any(k in l_low for k in ("salary", "salaire", "compensation", "rémun")):
                        await el.fill("58000")
                    elif any(k in l_low for k in ("year", "année", "experience", "expérience")):
                        await el.fill("6")
                    elif is_req:
                        await el.fill("6")
                elif "linkedin" in l_low:
                    await el.fill("https://www.linkedin.com/in/xvimnt")
                elif any(k in l_low for k in ("twitter", "google scholar", "design portfolio", "other website", "blog", "personal website")):
                    if is_req:
                        await el.fill("https://github.com/xvimnt")
                elif "github" in l_low or "website" in l_low or "portfolio" in l_low:
                    await el.fill("https://github.com/xvimnt")
                elif "location" in l_low or "city" in l_low or "ville" in l_low:
                    await el.fill("Paris, France")
                    await asyncio.sleep(0.8)
                    opt = page.locator("[role='option']").first
                    if await opt.count() > 0 and await opt.is_visible():
                        await opt.click()
                elif "internship agreement" in l_low or "convention" in l_low:
                    await el.fill("Yes, ECE Paris (OMNES) provides a standard 6-month French internship agreement (convention de stage).")
                elif "school" in l_low or "university" in l_low or "école" in l_low:
                    await el.fill("ECE Paris (OMNES)")
                elif "year of study" in l_low or "current year" in l_low:
                    await el.fill("Final year Bachelor (Bac+3) in AI at ECE Paris")
                elif "graduat" in l_low:
                    await el.fill("July 2027")
                elif "duration" in l_low or "durée" in l_low:
                    await el.fill("6 months")
                elif any(k in l_low for k in ("relocate", "paris office", "three days", "on-site")):
                    await el.fill("Yes, I am already based in Paris (Courbevoie) and available on-site full-time.")
                elif "visa" in l_low or "work authorization" in l_low:
                    await el.fill("Valid French residence permit; open to discussing long-term CDI work authorization.")
                elif "salary" in l_low or "compensation" in l_low or "rémunération" in l_low:
                    await el.fill("54,000 - 62,000 EUR/year (58k-68k for AI/LLM roles, open to discuss)")
                elif "hear about" in l_low or "how did you hear" in l_low:
                    await el.fill("Welcome to the Jungle / LinkedIn")
                elif "langue" in l_low or "language" in l_low:
                    await el.fill("English (C1 - Fluent), French (C1 - Fluent), Spanish (Native)")
                elif "date" in l_low or "start" in l_low or "disponib" in l_low or "when" in l_low:
                    if not is_req and "if you answer" in l_low:
                        continue
                    await el.fill("Part-time / contract immediately; full-time (CDI) from April 2027")
                elif any(k in l_low for k in ("why", "motivation", "two reasons", "interested", "share with us", "comfortable")):
                    if not is_req and ("anything you would like" in l_low or "comfortable" in l_low):
                        if cover_letter_text and "anything you would like" in l_low:
                            await el.fill(cover_letter_text[:1200])
                        continue
                    if cover_letter_text and await el.evaluate("e => e.tagName === 'TEXTAREA'"):
                        await el.fill(cover_letter_text[:1200])
                    else:
                        print(f"  [{self.ats_name}] Skipping unmatched open question: {l_low[:80]!r}", flush=True)
                elif is_req:
                    # NEVER dump a canned bio into an unknown required field!
                    print(f"  [{self.ats_name}] Leaving unmatched required field empty: {l_low[:80]!r}", flush=True)

            # 3. Handle Ashby Yes/No buttons (question-aware), <select>, radio groups, and consent checkboxes
            try:
                await page.evaluate("""() => {
                    const negKeywords = ['rqth', 'disability', 'handicap', 'fonction publique', 'public official', 'politically exposed', 'palo alto', 'san francisco', 'new york', 'london', 'amsterdam', 'berlin'];
                    const skipKeywords = ['sponsor', 'sponsord', 'visa', 'h-1b', 'united states', 'work permit'];
                    const posKeywords = ['authorized to work', 'right to work', 'paris', 'france', 'fluent', 'english', 'french', 'spanish'];
                    const btns = Array.from(document.querySelectorAll("button"));
                    for (const b of btns) {
                        const t = (b.innerText || '').trim().toUpperCase();
                        if (t !== 'YES' && t !== 'OUI' && t !== 'NO' && t !== 'NON') continue;
                        const qBox = b.closest('div[class*="field"], div[class*="Entry"], fieldset');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        if (skipKeywords.some(k => qText.includes(k))) continue;
                        const wantNo = negKeywords.some(k => qText.includes(k));
                        const wantYes = !wantNo && posKeywords.some(k => qText.includes(k));
                        if ((wantNo && (t === 'NO' || t === 'NON')) || (wantYes && (t === 'YES' || t === 'OUI'))) {
                            b.click();
                        }
                    }
                    const selects = Array.from(document.querySelectorAll("select"));
                    for (const s of selects) {
                        if (s.offsetParent === null || (s.value && s.selectedIndex > 0)) continue;
                        const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                        if (!opts.length) continue;
                        const qBox = s.closest('div[class*="field"], div[class*="Entry"], fieldset');
                        const qText = (qBox ? qBox.innerText : '').toLowerCase();
                        let pick = null;
                        if (qText.includes('gender') || qText.includes('genre') || qText.includes('sexe') || qText.includes('pronoun')) {
                            pick = opts.find(o => {
                                const t = o.text.trim().toLowerCase();
                                return t === 'man' || t === 'male' || t === 'homme' || t === 'masculin' || t.includes('he/him') || t.includes('he/his');
                            });
                        } else if (qText.includes('arabic') || qText.includes('arabe') || qText.includes('dutch') || qText.includes('nederlands') || qText.includes('german') || qText.includes('deutsch') || qText.includes('italian')) {
                            pick = opts.find(o => ['no', 'non', 'none', 'aucun'].includes(o.text.trim().toLowerCase()));
                        } else if (qText.includes('amsterdam') || qText.includes('netherlands')) {
                            pick = opts.find(o => ['no', 'non'].includes(o.text.trim().toLowerCase()));
                        } else if (qText.includes('language') || qText.includes('langue')) {
                            pick = opts.find(o => ['english', 'french', 'français', 'spanish', 'espagnol'].some(k => o.text.trim().toLowerCase() === k || o.text.trim().toLowerCase().startsWith(k + ' ')));
                        } else if (qText.includes('country') || qText.includes('pays')) {
                            pick = opts.find(o => o.text.trim().toLowerCase() === 'france');
                        } else if (negKeywords.some(k => qText.includes(k))) {
                            pick = opts.find(o => ['no', 'non'].includes(o.text.trim().toLowerCase()));
                        }
                        if (pick) {
                            s.value = pick.value;
                            s.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name).filter(Boolean));
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n);
                        if (!grp.some(r => r.checked) && grp.length > 0) {
                            const qBox = grp[0].closest('div[class*="field"], div[class*="Entry"], fieldset');
                            const qText = (qBox ? qBox.innerText : '').toLowerCase();
                            const radioLabel = (r) => (r.labels && r.labels[0] ? r.labels[0].innerText : (r.closest('label')?.innerText || '')).toLowerCase();
                            let best = null;
                            if (qText.includes('gender') || qText.includes('pronoun')) {
                                best = grp.find(r => {
                                    const t = radioLabel(r);
                                    return t === 'man' || t === 'male' || t === 'homme' || t.includes('he/his') || t.includes('he/him');
                                });
                            } else if (qText.includes('sponsor') || qText.includes('sponsord') || qText.includes('h-1b') || qText.includes('united states')) {
                                // Do NOT auto-answer sponsorship/US-visa radios (user is on a French student visa)
                                continue;
                            } else if (qText.includes('visa') || qText.includes('residence permit')) {
                                best = grp.find(r => {
                                    const t = radioLabel(r);
                                    return t.includes('valid visa') || t.includes('residence permit') || t.includes('authorized');
                                });
                            }
                            if (!best) {
                                if (qText.includes('arabic') || qText.includes('arabe') || qText.includes('dutch') || qText.includes('nederlands') || qText.includes('german') || qText.includes('deutsch') || qText.includes('italian')) {
                                    best = grp.find(r => ['no', 'non'].includes(radioLabel(r).trim()));
                                } else if (qText.includes('amsterdam') || qText.includes('netherlands')) {
                                    best = grp.find(r => ['no', 'non'].includes(radioLabel(r).trim()));
                                } else if (qText.includes('contract') && qText.includes('prefer')) {
                                    best = grp.find(r => ['cdi', 'permanent', 'full-time', 'full time'].some(k => radioLabel(r).includes(k)));
                                } else if (qText.includes('available') || qText.includes('availability') || qText.includes('how many days')) {
                                    best = grp.find(r => ['5', 'full', 'immediate', 'asap', 'now', 'any', 'less than 1', '1 month'].some(k => radioLabel(r).includes(k)));
                                } else if (negKeywords.some(k => qText.includes(k))) {
                                    best = grp.find(r => {
                                        const txt = radioLabel(r);
                                        return txt.includes('no') || txt.includes('non') || txt.includes('do not');
                                    });
                                } else if (qText.includes('data consent') || qText.includes('interview recording') || qText.includes('recording consent')) {
                                    best = grp.find(r => {
                                        const txt = radioLabel(r).trim();
                                        return txt.includes('do not agree') || txt.includes('opt out') || txt.includes('decline') || txt === 'no' || txt === 'non';
                                    }) || grp.find(r => {
                                        const txt = radioLabel(r).trim();
                                        return txt.includes('i agree') || txt === 'yes' || txt === 'oui';
                                    });
                                } else if (qText.includes('able to work in one of our offices')) {
                                    best = grp.find(r => radioLabel(r).trim().startsWith('yes, and i already live'));
                                } else if (qText.includes('authorized to work') || qText.includes('paris') || qText.includes('france') || qText.includes('english') || qText.includes('french') || qText.includes('spanish')) {
                                    best = grp.find(r => {
                                        const txt = radioLabel(r).trim();
                                        return txt.includes('c1') || txt.includes('c2') || txt.includes('fluent') || txt.includes('courant') || txt.includes('professional') || txt === 'yes' || txt === 'oui' || txt.startsWith('yes,') || txt.startsWith('oui,');
                                    });
                                }
                            }
                            if (best) best.click();
                        }
                    }
                    // Group checkboxes by enclosing field container (avoid checking every city in multi-location groups)
                    const allCbs = Array.from(document.querySelectorAll("input[type='checkbox']")).filter(cb => cb.offsetParent !== null);
                    const cbGroups = new Map();
                    for (const cb of allCbs) {
                        const box = cb.closest('div[class*="field"], div[class*="Entry"], fieldset') || cb.parentElement;
                        if (!cbGroups.has(box)) cbGroups.set(box, []);
                        cbGroups.get(box).push(cb);
                    }
                    for (const [box, cbs] of cbGroups.entries()) {
                        if (cbs.some(cb => cb.checked)) continue;
                        const boxTxt = (box ? box.innerText : '').toLowerCase();
                        const cbLabel = (cb) => ((cb.labels && cb.labels[0] ? cb.labels[0].innerText : '') + ' ' + (cb.name || '')).toLowerCase();
                        const boxReq = !!(box && (
                            box.querySelector("label[class*='required'], [class*='_required_']") ||
                            boxTxt.includes('*') ||
                            boxTxt.includes('how did you hear') ||
                            boxTxt.includes('source')
                        ));
                        if (cbs.length > 1 && boxTxt.includes('paris') && (boxTxt.includes('bordeaux') || boxTxt.includes('berlin') || boxTxt.includes('barcelona'))) {
                            const parisCb = cbs.find(cb => cbLabel(cb).includes('paris'));
                            if (parisCb) parisCb.click();
                        } else if (cbs.length > 1 && boxReq) {
                            const prefs = ['welcome to the jungle', 'wttj', 'linkedin offer', 'linkedin', 'job board', 'other'];
                            let pick = null;
                            for (const kw of prefs) {
                                pick = cbs.find(cb => cbLabel(cb).includes(kw));
                                if (pick) break;
                            }
                            (pick || cbs[0]).click();
                        } else {
                            for (const cb of cbs) {
                                const lbl = cbLabel(cb) + ' ' + boxTxt;
                                if (cb.required || cb.getAttribute('aria-required') === 'true' || ['agree', 'consent', 'privacy', 'accept', 'gdpr', 'rgpd'].some(k => lbl.includes(k)) || cbs.length === 1) {
                                    cb.click();
                                }
                            }
                        }
                    }
                }""")
            except Exception:
                pass

            await asyncio.sleep(1.5)
            submit_btn = page.locator("button[type='submit']:visible, button:has-text('SUBMIT APPLICATION'):visible, button:has-text('Submit Application'):visible, button:has-text('Submit'):visible, button:has-text('Envoyer'):visible, button:has-text('Soumettre'):visible").first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()
                strict_success = [
                    "application submitted", "successfully submitted", "your application was successfully submitted",
                    "thank you for applying", "thanks for applying",
                    "we have received your application", "we've received your application",
                    "received your application", "your application has been submitted",
                    "your application has been received", "votre candidature a bien été",
                    "candidature envoyée", "merci pour votre candidature",
                    "carefully review your application", "we'll carefully review",
                ]
                for _ in range(10):
                    await asyncio.sleep(1.2)
                    txt = (await page.inner_text("body")).lower()
                    if any(k in txt for k in strict_success):
                        return True, "Confirmed Ashby submission"
                    if any(k in txt for k in (
                        "limit candidates to",
                        "within a 90 day window",
                        "within a 180 day window",
                        "you've reached this limit",
                        "you’ve reached this limit",
                        "you have reached this limit",
                        "check back and apply again once this period has passed",
                        "already received multiple applications",
                        "our records show you applied",
                    )):
                        return False, "[BLOCKER:rate_limit] Ashby application limit / cooldown reached"
                    has_cap = await page.evaluate("""() => {
                        const ifs = Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i]"));
                        return ifs.some(f => {
                            const r = f.getBoundingClientRect();
                            return r.width > 80 && r.height > 70 && f.offsetParent !== null;
                        });
                    }""")
                    if has_cap:
                        return False, "Ashby reCAPTCHA/Turnstile challenge"
                try:
                    errs = await page.locator("[class*='error']:visible, [role='alert']:visible").all_inner_texts()
                    errs = [e.strip() for e in errs if e.strip()]
                    if errs:
                        print(f"  [{self.ats_name}] Validation errors: {errs[:5]}", flush=True)
                        return False, f"Ashby validation error: {errs[0][:120]}"
                except Exception:
                    pass

            return False, "Ashby submit button not found or unconfirmed"
        except Exception as e:
            return False, str(e)


class GreenhouseHandler(BaseATSHandler):
    ats_name = "Greenhouse"
    domains = ["job-boards.greenhouse.io", "boards.greenhouse.io", "greenhouse.io", "grnh.se"]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return any(d in domain for d in self.domains) or "greenhouse.io" in u or "gh_jid=" in u

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading Greenhouse form: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3)

            gh_iframe = page.locator("iframe#grnhse_iframe, iframe[src^='https://boards.greenhouse.io'], iframe[src^='https://job-boards.greenhouse.io'], iframe[src^='https://job-boards.eu.greenhouse.io']").first
            if await gh_iframe.count() > 0:
                src = await gh_iframe.get_attribute("src")
                if src and "googleapis.com" not in src and "proxy.html" not in src:
                    await page.goto(src, wait_until="domcontentloaded", timeout=40000)
                    await asyncio.sleep(2.5)
            elif "greenhouse.io" not in page.url.lower():
                gh_link = page.locator("a[href*='greenhouse.io']:visible").first
                if await gh_link.count() > 0:
                    href = await gh_link.get_attribute("href")
                    if href:
                        print(f"  [{self.ats_name}] Following Apply link -> {href}", flush=True)
                        await page.goto(href, wait_until="domcontentloaded", timeout=40000)
                        await asyncio.sleep(2.5)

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

            # 3. Fill custom plain text questions (skipping React-Select comboboxes)
            inps = page.locator("input[type='text']:visible, textarea:visible")
            cnt = await inps.count()
            for i in range(cnt):
                el = inps.nth(i)
                el_id = (await el.get_attribute("id") or "").lower()
                el_role = (await el.get_attribute("role") or "").lower()
                el_cls = (await el.get_attribute("class") or "").lower()
                el_auto = (await el.get_attribute("aria-autocomplete") or "").lower()
                if (
                    el_id in ["first_name", "last_name", "email", "phone", "country", "school--0", "degree--0"]
                    or el_role == "combobox"
                    or el_auto == "list"
                    or "select__input" in el_cls
                ):
                    continue
                is_in_select = await el.evaluate("e => !!e.closest('.select__control, .select-shell')")
                if is_in_select:
                    continue
                val = await el.input_value()
                if val and len(val.strip()) > 1:
                    continue
                lbl = await el.evaluate("""e => {
                    if (e.id) {
                        const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`);
                        if (l && l.innerText.trim()) return l.innerText.trim();
                    }
                    const lb = e.getAttribute('aria-labelledby');
                    if (lb) {
                        const txt = lb.split(/\\s+/).map(id => document.getElementById(id)?.innerText?.trim() || '').filter(Boolean).join(' ');
                        if (txt) return txt;
                    }
                    if (e.labels && e.labels[0] && e.labels[0].innerText.trim()) return e.labels[0].innerText.trim();
                    const al = e.getAttribute('aria-label');
                    if (al && al.trim()) return al.trim();
                    const p = e.closest('.field, .input-wrapper, div');
                    return p ? (p.querySelector('label')?.innerText || p.innerText || '').slice(0, 180) : '';
                }""")
                l_low = (lbl or "").lower()
                is_textarea = await el.evaluate("e => e.tagName === 'TEXTAREA'")
                if any(k in l_low for k in ("twitter", "x url", "other url", "google scholar", "blog")):
                    continue
                elif "preferred first name" in l_low or "preferred name" in l_low:
                    await el.fill("Javier")
                elif "linkedin" in l_low:
                    await el.fill("https://www.linkedin.com/in/xvimnt")
                elif "github" in l_low:
                    await el.fill("https://github.com/xvimnt")
                elif "website" in l_low or "portfolio" in l_low:
                    await el.fill(self.candidate.get("portfolio", "https://xvimnt.ai.studio"))
                elif any(k in l_low for k in ("current company", "company name", "employer", "entreprise", "organization")):
                    await el.fill(self.candidate.get("company") or "Ufinet / Pavus AI")
                elif any(k in l_low for k in ("salary", "salaire", "compensation", "rémun", "remun")):
                    await el.fill("54,000 - 62,000 EUR/year (58k-68k for AI/LLM roles, open to discuss)")
                elif any(k in l_low for k in ("located in", "willing to relocate", "relocate", "where are you based", "city", "location")):
                    await el.fill("Paris, France (Courbevoie) — already based locally")
                elif any(k in l_low for k in ("start date", "availability", "disponib", "notice period", "when can you start")):
                    await el.fill("Part-time immediately; full-time (CDI) from April 2027")
                elif any(k in l_low for k in ("school", "university", "école", "ecole")):
                    await el.fill("ECE Paris (OMNES Education)")
                elif any(k in l_low for k in ("degree", "diplôme", "diplome")):
                    await el.fill("Bachelor in Artificial Intelligence (Bac+3)")
                elif is_textarea and cover_letter_text and any(k in l_low for k in ("cover letter", "motivation", "why", "interested", "additional", "anything else", "about yourself")):
                    await el.fill(cover_letter_text[:1500])
                else:
                    # NEVER dump a canned bio into an unknown field!
                    print(f"  [Greenhouse] Skipping unmatched text field: {lbl[:90]!r}", flush=True)

            # 4. Comboboxes (React-Select in Greenhouse) — strict truthful match ONLY (NEVER blindly pick option[0]!)
            try:
                combos = page.locator("input[role='combobox']:visible, input.select__input:visible")
                c_cnt = await combos.count()
                for i in range(c_cnt):
                    cb = combos.nth(i)
                    if not await cb.is_visible():
                        continue
                    cb_cls = (await cb.get_attribute("class") or "").lower()
                    if "iti__search-input" in cb_cls or await cb.evaluate("e => !!e.closest('.iti')"):
                        continue
                    # Skip if combobox already has a selected value
                    already_val = await cb.evaluate("""e => {
                        const ctrl = e.closest('.select__control, .select-shell');
                        if (!ctrl) return false;
                        return !!ctrl.querySelector('.select__single-value, .select__multi-value');
                    }""")
                    if already_val:
                        continue
                    lbl = await cb.evaluate("""e => {
                        if (e.id) {
                            const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`);
                            if (l && l.innerText.trim()) return l.innerText.trim();
                        }
                        const lb = e.getAttribute('aria-labelledby');
                        if (lb) {
                            const txt = lb.split(/\\s+/).map(id => document.getElementById(id)?.innerText?.trim() || '').filter(Boolean).join(' ');
                            if (txt) return txt;
                        }
                        const al = e.getAttribute('aria-label');
                        if (al && al.trim()) return al.trim();
                        let cur = e.parentElement;
                        for (let i = 0; i < 7 && cur; i++) {
                            const cls = (cur.className || '').toString();
                            if (/select__input|select__value|select__control|select-shell/.test(cls)) {
                                cur = cur.parentElement;
                                continue;
                            }
                            const l = cur.querySelector('label');
                            if (l && l.innerText.trim()) return l.innerText.trim();
                            const t = (cur.innerText || '').trim();
                            if (t && t.length < 300 && t.toLowerCase() !== 'select...' && !t.toLowerCase().startsWith('sélectionner')) {
                                return t.slice(0, 180);
                            }
                            cur = cur.parentElement;
                        }
                        return '';
                    }""")
                    l_low = (lbl or "").lower()
                    exact_choices = None
                    search_kws = []

                    if any(k in l_low for k in ("arabic", "arabe", "dutch", "nederlands", "german", "deutsch", "italian", "mandarin", "chinese", "japanese", "russian", "portuguese")):
                        exact_choices = ["no", "non", "none", "aucun"]
                    elif any(k in l_low for k in ("neighbouring france", "neighboring france", "pays limitrophe")):
                        exact_choices = ["no", "non"]
                    elif any(k in l_low for k in ("amsterdam", "netherlands", "holland", "rotterdam", "utrecht", "london", "berlin", "munich", "zurich", "dublin", "stockholm")) and not any(k in l_low for k in ("paris", "france")):
                        exact_choices = ["no", "non"]
                    elif any(k in l_low for k in ("rqth", "disability", "handicap", "veteran", "hispanic", "latino")):
                        exact_choices = ["no", "non", "prefer not", "i do not wish", "decline"]
                    elif any(k in l_low for k in ("privacy", "data protection", "confidentialit", "gdpr", "rgpd", "consent", "acknowledge", "certify", "true and correct")):
                        exact_choices = ["yes", "oui", "i acknowledge", "acknowledge", "i accept", "j'accepte", "i agree", "i certify", "agree", "accept", "d'accord"]
                    elif "gender" in l_low or "genre" in l_low or "sexe" in l_low or "pronoun" in l_low:
                        exact_choices = ["male", "man", "homme", "masculin", "he/him", "he/his"]
                    elif "nationality" in l_low or "nationalit" in l_low:
                        exact_choices = ["guatemala", "guatemalan", "guatémaltèque"]
                        search_kws = ["Guatemala"]
                    elif "time zone" in l_low or "timezone" in l_low or "fuseau horaire" in l_low:
                        search_kws = ["CET", "UTC+1", "Europe/Paris", "Paris"]
                    elif any(k in l_low for k in ("highest diploma", "qualification achieved", "highest degree")):
                        search_kws = ["Bachelor", "Bac+3", "Bac +3", "Licence"]
                    elif "cities are you available" in l_low:
                        search_kws = ["Paris"]
                    elif any(k in l_low for k in ("speak french", "french fluently", "français", "francais", "proficiency in french")) or ("french" in l_low and any(k in l_low for k in ("fluent", "speak", "level", "niveau"))):
                        exact_choices = ["yes", "oui", "fluent", "courant", "c1", "c2", "bilingual", "bilingue", "professional", "professionnel", "native"]
                    elif any(k in l_low for k in ("speak english", "english fluently", "proficiency in english")) or ("english" in l_low and any(k in l_low for k in ("fluent", "speak", "level", "niveau"))):
                        exact_choices = ["yes", "oui", "fluent", "courant", "c1", "c2", "bilingual", "bilingue", "professional", "professionnel", "native"]
                    elif any(k in l_low for k in ("speak spanish", "spanish fluently", "espagnol")):
                        exact_choices = ["yes", "oui", "native", "natif", "fluent", "courant", "c2", "bilingual", "bilingue"]
                    elif any(k in l_low for k in ("based in france", "located in france", "reside in france", "live in france", "based in paris", "located in paris", "live in paris", "authorized to work", "authorised to work", "legally authorized", "legally authorised", "work authorization", "autorisé à travailler")):
                        exact_choices = ["yes", "oui"]
                    elif any(k in l_low for k in ("paris", "île-de-france", "ile-de-france", "courbevoie")) and any(k in l_low for k in ("office", "days per week", "hybrid", "on-site", "onsite", "commut", "relocat", "presentiel", "présentiel", "in-person", "bureau")):
                        exact_choices = ["yes", "oui"]
                    elif any(k in l_low for k in ("currently an employee", "current employee", "previously worked", "ever worked", "former employee", "ancien salari", "travaillez-vous actuellement", "déjà travaillé", "non-compete", "family member", "relatives employed", "conflict of interest", "fonction publique", "public official")):
                        exact_choices = ["no", "non"]
                    elif "graduation year" in l_low or "année de dipl" in l_low:
                        exact_choices = ["2026"]
                        search_kws = ["2026"]
                    elif "graduate in 2025 or 2026" in l_low:
                        exact_choices = ["yes", "oui"]
                    elif "sponsorship" in l_low or "require a visa" in l_low or "need a visa" in l_low:
                        # Do NOT default to "No" — user is on a student visa (leave for truthful manual review)
                        print(f"  [Greenhouse] Skipping sponsorship combobox for manual review: {lbl[:80]!r}", flush=True)
                        continue
                    elif "location" in l_low or "city" in l_low or "ville" in l_low:
                        search_kws = ["Paris, Île-de-France", "Paris, France", "Paris"]
                    elif "country" in l_low or "pays" in l_low:
                        exact_choices = ["france"]
                        search_kws = ["France"]
                    elif "school" in l_low or "établissement" in l_low or "etablissement" in l_low or "last degree" in l_low:
                        search_kws = ["ECE", "Other", "Autre"]
                    elif "degree" in l_low or "diplôme" in l_low or "diplome" in l_low:
                        search_kws = ["Bachelor", "Licence", "Bac+3", "Engineer"]
                    elif "hear" in l_low or "source" in l_low or "connu" in l_low:
                        search_kws = ["LinkedIn", "Welcome to the Jungle", "Job Board", "Other"]
                    elif "language" in l_low or "langue" in l_low:
                        exact_choices = ["english", "anglais", "french", "français", "spanish", "espagnol"]
                    else:
                        # Unknown combobox — DO NOT guess (prevents Arabic / Female / Amsterdam!)
                        print(f"  [Greenhouse] Skipping unmatched combobox: {lbl[:100]!r}", flush=True)
                        continue

                    await cb.scroll_into_view_if_needed()
                    await cb.click()
                    await asyncio.sleep(0.4)
                    picked = False

                    if exact_choices:
                        opts = page.locator("[role='option']:visible, [class*='select__option']:visible")
                        o_cnt = await opts.count()
                        for oi in range(o_cnt):
                            otxt = (await opts.nth(oi).inner_text() or "").strip().lower()
                            # Exact match or prefix match so 'male' NEVER matches 'female'!
                            if any(otxt == ch or otxt.startswith(ch + " ") or otxt.startswith(ch + "(") or otxt.startswith(ch + ",") for ch in exact_choices):
                                await opts.nth(oi).click()
                                picked = True
                                await asyncio.sleep(0.3)
                                break

                    if not picked and search_kws:
                        for kw in search_kws:
                            await cb.fill(kw)
                            await asyncio.sleep(1.0)
                            opts = page.locator("[role='option']:visible, [class*='select__option']:visible")
                            o_cnt = await opts.count()
                            for oi in range(o_cnt):
                                otxt = (await opts.nth(oi).inner_text() or "").strip().lower()
                                kw_low = kw.lower()
                                # Guard against substring trap (e.g. 'male' in 'female')
                                if kw_low == "male" and "female" in otxt:
                                    continue
                                if kw_low in otxt:
                                    await opts.nth(oi).click()
                                    picked = True
                                    await asyncio.sleep(0.3)
                                    break
                            if picked:
                                break

                    if not picked:
                        await cb.fill("")
                        await page.keyboard.press("Escape")
                        print(f"  [Greenhouse] Left combobox empty (no safe match): {lbl[:100]!r}", flush=True)
            except Exception as e:
                print(f"  [Greenhouse] Combobox loop error: {e}", flush=True)

            # 5. Handle intl-tel-input (.iti) country flag & phone number cleanly
            try:
                iti_btn = page.locator(".iti__selected-country:visible").first
                if await iti_btn.count() > 0:
                    await iti_btn.click()
                    await asyncio.sleep(0.4)
                    iti_search = page.locator(".iti__search-input:visible").first
                    if await iti_search.count() > 0:
                        await iti_search.fill("France")
                        await asyncio.sleep(0.4)
                    fr_item = page.locator("li[data-country-code='fr']:visible, [data-country-code='fr']:visible").first
                    if await fr_item.count() > 0:
                        await fr_item.click()
                        await asyncio.sleep(0.3)
                    else:
                        await page.keyboard.press("Escape")

                ph_loc = page.locator("input#phone, input[name*='phone']").first
                if await ph_loc.count() > 0 and await ph_loc.is_visible():
                    has_fr_flag = await page.locator(".iti__selected-country .iti__fr, .iti__flag.iti__fr").count() > 0
                    ph_val = self.candidate.get("phone_local", "0753425809") if has_fr_flag else self.candidate["phone"]
                    await ph_loc.click()
                    await ph_loc.fill("")
                    await ph_loc.fill(ph_val)
                    await ph_loc.evaluate("""e => {
                        e.dispatchEvent(new Event('input', { bubbles: true }));
                        e.dispatchEvent(new Event('change', { bubbles: true }));
                        e.dispatchEvent(new Event('blur', { bubbles: true }));
                    }""")
            except Exception:
                pass

            # 6. Check required / privacy / consent checkboxes
            try:
                cbs = page.locator("input[type='checkbox']")
                for ci in range(await cbs.count()):
                    cb = cbs.nth(ci)
                    if await cb.is_checked():
                        continue
                    is_req = await cb.evaluate("""e => {
                        if (e.required || e.getAttribute('aria-required') === 'true') return true;
                        const lbl = (e.labels && e.labels[0] ? e.labels[0].innerText : (e.closest('div, label')?.innerText || '')).toLowerCase();
                        return ['privacy', 'accept', 'agree', 'consent', 'accord', 'conservé', 'rgpd', 'gdpr'].some(k => lbl.includes(k));
                    }""")
                    if is_req:
                        await cb.check(force=True)
                        await asyncio.sleep(0.2)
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
                try:
                    errs = await page.locator("[class*='error']:visible, [role='alert']:visible").all_inner_texts()
                    errs = [e.strip() for e in errs if e.strip()]
                    if errs:
                        print(f"  [{self.ats_name}] Validation errors: {errs[:6]}", flush=True)
                        return False, f"Greenhouse validation error: {' | '.join(errs[:3])[:160]}"
                except Exception:
                    pass

            # Check actual blockers instead of falsely tagging missing fields as CAPTCHA
            sec_code = await page.evaluate("""() => {
                const inp = document.querySelector("input[name*='security_code'], input#security-input-0, [class*='security-code']");
                if (inp && inp.offsetParent !== null) return true;
                const txt = (document.body.innerText || '').toLowerCase();
                return txt.includes('enter the verification code') || txt.includes('8-character code') || txt.includes('security code');
            }""")
            if sec_code:
                return False, "Greenhouse requires email verification code"

            has_vis_cap = await page.evaluate("""() => {
                const ifs = Array.from(document.querySelectorAll("iframe[src*='hcaptcha' i], iframe[src*='recaptcha' i], iframe[src*='challenges.cloudflare.com' i], iframe[title*='challenge' i]"));
                return ifs.some(f => {
                    const r = f.getBoundingClientRect();
                    const cs = getComputedStyle(f);
                    return r.width > 80 && r.height > 60 && cs.display !== 'none' && cs.visibility === 'visible' && parseFloat(cs.opacity || '1') > 0;
                });
            }""")
            if has_vis_cap:
                return False, "Greenhouse visible CAPTCHA challenge"

            return False, "Greenhouse submit unconfirmed (check remaining required fields)"
        except Exception as e:
            return False, str(e)
