"""
Oracle Taleo CareerSection multi-step handler (Dassault Systèmes / 3DS, Société Générale).
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class TaleoCareerSectionHandler(BaseATSHandler):
    ats_name = "TaleoCareerSection"
    domains = [
        "www.3ds.com",
        "talentacquisition.3ds.com",
        "careers.societegenerale.com",
        "socgen.taleo.net",
        "taleo.net",
    ]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "taleo.net" in url or "3ds.com" in url

    async def _absorb_new_tab(self, page: Page) -> Page:
        """If a click opened a popup/new tab, capture its URL, close the extra tab, and stay on the original page."""
        ctx = page.context
        if len(ctx.pages) > 1:
            newest = ctx.pages[-1]
            try:
                await newest.wait_for_load_state("domcontentloaded", timeout=10000)
            except Exception:
                pass
            target_url = newest.url
            for p in ctx.pages:
                if p != page and not p.is_closed():
                    await p.close()
            if target_url and target_url != "about:blank" and target_url != page.url:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=35000)
                await asyncio.sleep(2)
        return page

    async def _fill_visible_step_fields(self, page: Page, cover_letter_text: str):
        # 1. Taleo AttachedFilesBlock: if existing PDF file is already listed, check its Relevant File (:selectionid) and Resume (:resumeselectionid)
        try:
            rel_boxes = page.locator("input[type='checkbox'][id$=':selectionid']:visible")
            if await rel_boxes.count() > 0:
                checked_any = await page.evaluate("""() => {
                    const rows = Array.from(document.querySelectorAll("tr"));
                    let ok = false;
                    for (const tr of rows) {
                        const txt = (tr.innerText || '').toLowerCase();
                        const sel = tr.querySelector("input[type='checkbox'][id$=':selectionid']");
                        const res = tr.querySelector("input[type='checkbox'][id$=':resumeselectionid']");
                        if (sel && txt.includes('.pdf')) {
                            if (!sel.checked) sel.click();
                            if (res && !res.checked) res.click();
                            ok = true;
                            break;
                        }
                    }
                    if (!ok) {
                        const firstSel = document.querySelector("input[type='checkbox'][id$=':selectionid']");
                        if (firstSel && !firstSel.checked) { firstSel.click(); ok = true; }
                    }
                    return ok;
                }""")
                if checked_any:
                    await asyncio.sleep(0.5)
        except Exception:
            pass

        # 2. Taleo ResumeParsingBlock (SG): clicking 'resumeUploadRadio' triggers JSF forceSubmit() postback that enables ResumeUploadInputFile
        try:
            upload_radio = page.locator("input[type='radio'][id*='resumeUploadRadio']").first
            if await upload_radio.count() > 0:
                if not await upload_radio.is_checked():
                    await upload_radio.click(force=True)
                    await asyncio.sleep(3.5)
                    try:
                        await page.wait_for_load_state("domcontentloaded", timeout=10000)
                    except Exception:
                        pass
                try:
                    await page.wait_for_function(
                        "() => { const f = document.querySelector(\"input[id*='ResumeUploadInputFile']\"); return f && !f.disabled; }",
                        timeout=10000
                    )
                    await asyncio.sleep(1.0)
                except Exception:
                    pass
                file_inp = page.locator("input[id*='ResumeUploadInputFile']").first
                if await file_inp.count() > 0 and self.cv_path.exists():
                    await file_inp.set_input_files(str(self.cv_path))
                    await asyncio.sleep(2.0)
        except Exception:
            pass

        # 3. Upload CV if visible file input and not yet attached on this step
        if self.cv_path.exists():
            try:
                file_inp = page.locator("input[type='file']:visible").first
                if await file_inp.count() > 0:
                    body_low = (await page.locator("body").inner_text()).lower()
                    if "javier_monterroso" not in body_low and "cv_javier_monterroso" not in body_low:
                        await file_inp.set_input_files(str(self.cv_path))
                        await asyncio.sleep(2)
                        attach_btn = page.locator(
                            "input[id*='attachFileCommand']:visible, "
                            "input[value*='Attach' i]:visible, input[value*='Upload' i]:visible, "
                            "input[value*='Joindre' i]:visible, button:has-text('Attach'):visible, "
                            "button:has-text('Joindre'):visible"
                        ).first
                        if await attach_btn.count() > 0:
                            await attach_btn.click()
                            await asyncio.sleep(3)
                            # Re-ensure :selectionid is checked after attaching
                            await page.evaluate("""() => {
                                const sels = Array.from(document.querySelectorAll("input[type='checkbox'][id$=':selectionid']"));
                                const res = Array.from(document.querySelectorAll("input[type='checkbox'][id$=':resumeselectionid']"));
                                if (sels.length && !sels.some(c => c.checked)) sels[sels.length - 1].click();
                                if (res.length && !res.some(c => c.checked)) res[res.length - 1].click();
                            }""")
            except Exception:
                pass

        # Fill empty visible textareas / text inputs
        try:
            inps = page.locator("input[type='text']:visible, textarea:visible")
            cnt = await inps.count()
            for i in range(cnt):
                el = inps.nth(i)
                if not await el.is_editable():
                    continue
                val = await el.input_value()
                if val and len(val.strip()) > 0:
                    # Truncate Taleo parsed textareas/fields (e.g. Key Competencies max 1000 chars)
                    if len(val) > 950:
                        await el.fill(val[:950].rstrip())
                    continue
                meta = await el.evaluate("""e => {
                    const cls = (e.className || '').toString().toLowerCase();
                    if (cls.includes('select2') || cls.includes('search')) return {skip: true};
                    const lbl = (e.labels && e.labels[0] ? e.labels[0].innerText : '') ||
                                (e.closest('tr, div, td, li')?.innerText || '');
                    const is_ta = e.tagName === 'TEXTAREA';
                    const req = e.required || e.getAttribute('aria-required') === 'true' || lbl.includes('*') || lbl.toLowerCase().includes('obligatoire');
                    return {skip: false, req, is_ta, lbl: lbl.toLowerCase(), id: (e.id || '').toLowerCase()};
                }""")
                if meta.get("skip") or (not meta.get("req") and not meta.get("is_ta")):
                    continue
                lbl = meta.get("lbl", "")
                if "first" in lbl or "prénom" in lbl:
                    await el.fill(self.candidate["first_name"])
                elif "last" in lbl or "nom" in lbl:
                    await el.fill(self.candidate["last_name"])
                elif "email" in lbl or "courriel" in lbl:
                    await el.fill(self.candidate["email"])
                elif "phone" in lbl or "téléphone" in lbl:
                    await el.fill(self.candidate["phone_local"])
                elif "city" in lbl or "ville" in lbl:
                    await el.fill(self.candidate["city"])
                elif "postal" in lbl or "zip" in lbl:
                    await el.fill(self.candidate["postal_code"])
                elif "school" in lbl or "école" in lbl or "university" in lbl:
                    await el.fill(self.candidate["school"])
                elif "linkedin" in lbl:
                    await el.fill(self.candidate["linkedin"])
                elif "explanation" in meta.get("id", "") or "si oui" in lbl:
                    await el.fill("Aucune inscription professionnelle ou certification financière requise (étudiant en stage IA - ECE Paris).")
                elif "letter" in lbl or "motivation" in lbl or meta.get("is_ta"):
                    await el.fill(cover_letter_text or "Candidature au stage en Intelligence Artificielle (ECE Paris / Bac+3).")
                else:
                    await el.fill("Disponible immédiatement pour un stage de 6 mois.")
        except Exception:
            pass

        # Question-aware <select>, radio, checkbox handling
        try:
            await page.evaluate("""() => {
                const selects = Array.from(document.querySelectorAll("select"));
                for (const s of selects) {
                    if (s.offsetParent === null) continue;
                    const cur = s.value || '';
                    if (cur && cur !== '-1' && cur !== '0' && s.selectedIndex > 0) continue;
                    const opts = Array.from(s.options).filter(o => o.value && o.value !== '-1' && !o.disabled && !o.text.toLowerCase().includes('select') && !o.text.toLowerCase().includes('sélectionn'));
                    if (!opts.length) continue;
                    const qText = (s.closest('tr, div, fieldset, li')?.innerText || '').toLowerCase();
                    const req = s.required || s.getAttribute('aria-required') === 'true' || qText.includes('*') || qText.includes('rqth') || qText.includes('disability') || qText.includes('handicap');
                    if (!req) continue;
                    let pick = null;
                    if (qText.includes('country') || qText.includes('pays')) {
                        pick = opts.find(o => o.text.toLowerCase().includes('france'));
                    } else if (qText.includes('dipl') || qText.includes('degree') || qText.includes('education') || qText.includes('niveau')) {
                        pick = opts.find(o => o.text.toLowerCase().includes('bachelor') || o.text.toLowerCase().includes('bac +3') || o.text.toLowerCase().includes('bac+3') || o.text.toLowerCase().includes('licence'));
                    } else if (qText.includes('language') || qText.includes('langue') || qText.includes('english') || qText.includes('french')) {
                        pick = opts.find(o => o.text.toLowerCase().includes('c1') || o.text.toLowerCase().includes('fluent') || o.text.toLowerCase().includes('courant'));
                    } else if (qText.includes('rqth') || qText.includes('handicap') || qText.includes('disability') || qText.includes('sponsor') || qText.includes('visa') || qText.includes('previous') || qText.includes('déjà travaillé')) {
                        pick = opts.find(o => o.text.toLowerCase() === 'no' || o.text.toLowerCase() === 'non');
                    } else {
                        pick = opts.find(o => o.text.toLowerCase() === 'yes' || o.text.toLowerCase() === 'oui');
                    }
                    s.value = (pick || opts[0]).value;
                    s.dispatchEvent(new Event('change', { bubbles: true }));
                }

                const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                const names = new Set(radios.map(r => r.name).filter(Boolean));
                const noKeywords = ['rqth', 'handicap', 'disability', 'sponsor', 'visa', 'former', 'ancien', 'inscriptions professionnelles', 'certifications', 'permis d’exercice', 'cpa', 'cfa', 'condamnation', 'proche', 'famille', 'déjà travaillé'];
                for (const n of names) {
                    if (n.includes('ResumeUpload') || n.includes('resumeUpload')) continue;
                    const grp = radios.filter(r => r.name === n && (r.offsetParent !== null || (r.labels && r.labels[0] && r.labels[0].offsetParent !== null)));
                    if (!grp.length) continue;
                    const qText = (grp[0].closest('tr, div, fieldset')?.innerText || '').toLowerCase();
                    const wantNo = noKeywords.some(k => qText.includes(k));
                    if (grp.some(r => r.checked) && !wantNo) continue;
                    const pick = grp.find(r => {
                        const l = (r.labels && r.labels[0] ? r.labels[0].innerText : r.parentElement?.innerText || '').toLowerCase();
                        return wantNo ? (l.includes('no') || l.includes('non')) : (l.includes('yes') || l.includes('oui'));
                    }) || grp[0];
                    if (!pick.checked) {
                        if (pick.labels && pick.labels[0]) pick.labels[0].click();
                        else pick.click();
                    }
                }

                const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
                for (const cb of cbs) {
                    if (cb.offsetParent === null || cb.checked) continue;
                    const qText = (cb.closest('tr, div, label')?.innerText || '').toLowerCase();
                    if (cb.required || qText.includes('*') || qText.includes('consent') || qText.includes('accept') || qText.includes('certif') || qText.includes('rgpd')) {
                        cb.click();
                    }
                }
            }""")
        except Exception:
            pass

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            await asyncio.sleep(2.5)

            for sel in ["button#onetrust-accept-btn-handler", "button:has-text('Tout accepter')", "button:has-text('Accepter')", "button:has-text('Accept all')", "button:has-text('Accept')"]:
                try:
                    b = page.locator(sel).first
                    if await b.count() > 0 and await b.is_visible():
                        await b.click()
                        await asyncio.sleep(1)
                        break
                except Exception:
                    pass

            if "jobapply.ftl" not in page.url.lower() and "taleo.net" not in page.url.lower() and "talentacquisition.3ds.com" not in page.url.lower():
                for sel in [
                    "a:has-text('Apply now')", "a:has-text('Apply')", "button:has-text('Apply')",
                    "a:has-text('Postuler')", "button:has-text('Postuler')", "a:has-text('Je postule')"
                ]:
                    try:
                        b = page.locator(sel).first
                        if await b.count() > 0 and await b.is_visible():
                            await b.click()
                            await asyncio.sleep(3.5)
                            page = await self._absorb_new_tab(page)
                            break
                    except Exception:
                        pass

            # Attempt Google SSO if redirected to Taleo login.jsf
            if "login.jsf" in page.url.lower():
                g_btn = page.locator("a:has-text('Google'), button:has-text('Google'), [id*='google' i], [title*='Google' i]").first
                if await g_btn.count() > 0 and await g_btn.is_visible():
                    await g_btn.click()
                    await asyncio.sleep(5)
                    page = await self._absorb_new_tab(page)

            if "login.jsf" in page.url.lower() or await page.locator("input[type='password']:visible").count() > 0:
                return False, f"Taleo session expired / login required ({page.url})"

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ["already applied", "vous avez déjà postulé", "déjà candidaté", "submission completed", "c’est dans la boîte", "c'est dans la boîte"]):
                return True, f"Already applied on Taleo ({page.url})"
            if any(k in body_init for k in ["no longer available", "n'est plus disponible", "n’est plus disponible", "job posting is no longer open", "offre n'est plus"]):
                return False, "Taleo job closed"

            stalled = 0
            last_sig = ""
            for step in range(12):
                body_now = (await page.locator("body").inner_text()).lower()
                if any(k in body_now for k in [
                    "thank you for your application", "your application has been received",
                    "votre candidature a bien été", "submission completed",
                    "candidature envoyée", "merci pour votre candidature",
                    "c’est dans la boîte", "c'est dans la boîte",
                    "vous avez déjà postulé"
                ]):
                    return True, f"Confirmed Taleo submission on {page.url}"

                # Legal disclaimer step
                disc_btn = page.locator("#et-ef-content-flowTemplate-LegalDisclaimerPage-legalDisclaimerContinueButton").first
                if await disc_btn.count() > 0 and await disc_btn.is_visible():
                    await disc_btn.click()
                    await asyncio.sleep(3)
                    continue

                await self._fill_visible_step_fields(page, cover_letter_text)
                await asyncio.sleep(0.8)

                # Final Submit button
                submit_btn = page.locator(
                    "input#et-ef-content-ftf-submitCmdBottom:visible, "
                    "input[id$='submitButton']:visible, "
                    "input[id*='submitCmd' i]:visible, "
                    "input[id*='submit' i][type='button']:visible, "
                    "input[type='button'][value='Submit']:visible, "
                    "input[type='submit'][value='Submit']:visible, "
                    "input[value*='Soumettre']:visible, "
                    "input[value*='Envoyer']:visible, "
                    "button:has-text('Submit'):visible, "
                    "button:has-text('Soumettre'):visible"
                ).first
                if await submit_btn.count() > 0:
                    print(f"[{self.ats_name}] Clicking final Submit (step {step+1})...", flush=True)
                    await submit_btn.scroll_into_view_if_needed()
                    await submit_btn.click()
                    body_after = ""
                    title_after = ""
                    for _ in range(12):
                        await asyncio.sleep(1)
                        body_after = (await page.locator("body").inner_text()).lower()
                        title_after = (await page.title()).lower()
                        if any(k in body_after for k in [
                            "thank you", "merci pour votre candidature", "merci d'avoir postulé",
                            "c’est dans la boîte", "c'est dans la boîte", "notre équipe de recruteurs va l",
                            "submitted", "envoyée", "prise en compte", "enregistrée", "transmise",
                            "bien reçu", "application has been received",
                            "candidature a bien été", "candidature envoyée",
                            "candidature enregistrée", "candidature transmise",
                            "submission completed", "félicitations", "vous avez postulé"
                        ]) or "thankyou" in page.url.lower() or "confirmation" in title_after or title_after.strip() == "votre candidature":
                            return True, f"Confirmed Taleo submission on {page.url}"
                    print(f"[{self.ats_name}] Post-submit title={title_after!r}, body={body_after[:400]!r}", flush=True)
                    break

                # Next / Save and Continue / Continue
                next_btn = page.locator(
                    "input[id*='SaveContinueCmd']:visible, input[id*='saveContinueCmd']:visible, "
                    "input[value*='Save and Continue']:visible, input[value*='Enregistrer et continuer']:visible, "
                    "input[value*='Sauvegarder et continuer']:visible, input[value='Continue']:visible, "
                    "input[value='Continuer']:visible, input[value='Next']:visible, input[value='Suivant']:visible, "
                    "button:has-text('Save and Continue'):visible, button:has-text('Continue'):visible, "
                    "button:has-text('Enregistrer et continuer'):visible, button:has-text('Sauvegarder et continuer'):visible"
                ).first
                sig = f"{page.url}|{await page.title()}|{body_now[:250]}"
                if await next_btn.count() > 0:
                    await next_btn.scroll_into_view_if_needed()
                    await next_btn.click()
                    await asyncio.sleep(3)
                    if sig == last_sig:
                        stalled += 1
                    else:
                        stalled = 0
                    last_sig = sig
                    if stalled >= 2:
                        errs = await page.locator(".error:visible, .message:visible, [class*='error' i]:visible").all_inner_texts()
                        errs = [e.strip() for e in errs if e.strip()]
                        print(f"[{self.ats_name}] Stalled on {page.url}, errors={errs[:4]}", flush=True)
                        break
                else:
                    break

            return False, f"Taleo multi-step form did not confirm (URL: {page.url})"
        except Exception as e:
            return False, str(e)
