"""
SmartRecruiters candidate portal handler (oneclick-ui).
Handles Shadow DOM spl-* web components, auto-parsed resume cleanup
(open/incomplete experience forms & hallucinated education entries with spl-dialog
confirmation), track-aware salary/availability fields, and /screening questions.
Never bypasses DataDome/CAPTCHAs and never defaults visa/sponsorship to "No".
"""

import asyncio
import json
import re
from typing import Dict, Any, Tuple, List, Optional
from playwright.async_api import Page, Locator
from ats_handlers.base_handler import BaseATSHandler


class SmartRecruitersHandler(BaseATSHandler):
    ats_name = "SmartRecruiters"
    domains = ["jobs.smartrecruiters.com", "smartrecruiters.com", "smartr.me"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "smartrecruiters" in url

    def _is_student_track(self, job: Dict[str, Any], page_url: str, page_title: str = "") -> bool:
        haystack = " ".join([
            str(job.get("title", "")),
            str(job.get("contract_type", "")),
            str(job.get("track", "")),
            str(job.get("job_type", "")),
            page_url,
            page_title,
        ]).lower()
        return any(k in haystack for k in ("stage", "intern", "alternance", "apprenti", "apprentice", "student", "étudiant", "etudiant"))

    def _salary_answer(self, job: Dict[str, Any], is_student: bool) -> Optional[str]:
        if job.get("salary"):
            return str(job["salary"])
        sal = self.candidate.get("salary_expectations")
        if is_student:
            if isinstance(sal, dict):
                return sal.get("stage_text") or sal.get("internship_text") or None
            return None
        if isinstance(sal, dict):
            return sal.get("default_text") or None
        if isinstance(sal, str) and sal.strip():
            return sal.strip()
        return None

    async def _has_captcha(self, page: Page) -> bool:
        try:
            if "geo.captcha-delivery.com" in page.url:
                return True
            if await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0:
                return True
            content = await page.content()
            if "geo.captcha-delivery.com" in content:
                return True
        except Exception:
            pass
        return False

    async def _click_spl_button(self, page: Page, selector: str) -> bool:
        """Scrolls an spl-button host into view and clicks its inner shadow <button>."""
        return bool(await page.evaluate(
            """(sel) => {
                const host = document.querySelector(sel);
                if (!host) return false;
                host.scrollIntoView({block: 'center', behavior: 'instant'});
                const btn = host.shadowRoot ? host.shadowRoot.querySelector('button') : host;
                if (!btn) return false;
                if (btn.disabled || host.hasAttribute('disabled')) return false;
                btn.click();
                return true;
            }""",
            selector,
        ))

    async def _click_spl_button_locator(self, loc: Locator) -> bool:
        try:
            if await loc.count() == 0:
                return False
            return bool(await loc.first.evaluate(
                """(host) => {
                    host.scrollIntoView({block: 'center', behavior: 'instant'});
                    const btn = host.shadowRoot ? host.shadowRoot.querySelector('button') : host;
                    if (!btn || btn.disabled || host.hasAttribute('disabled')) return false;
                    btn.click();
                    return true;
                }"""
            ))
        except Exception:
            return False

    async def _fill_phone_field(self, page: Page, raw_phone: str) -> None:
        """Selects France (+33) inside spl-phone-field Shadow DOM if empty, then fills input[type='tel']."""
        try:
            needs_country = await page.evaluate(
                """() => {
                    const pf = document.querySelector('spl-phone-field');
                    const sel = pf?.shadowRoot?.querySelector('spl-select');
                    return !sel || !sel.value;
                }"""
            )
            if needs_country:
                await page.evaluate(
                    """() => {
                        const pf = document.querySelector('spl-phone-field');
                        const sel = pf?.shadowRoot?.querySelector('spl-select');
                        const b = sel?.shadowRoot?.querySelector('button');
                        if (b) b.click();
                    }"""
                )
                await asyncio.sleep(0.4)
                await page.evaluate(
                    """() => {
                        const pf = document.querySelector('spl-phone-field');
                        const sel = pf?.shadowRoot?.querySelector('spl-select');
                        const opts = [...(sel?.querySelectorAll('spl-select-option') || [])];
                        const frOpt = opts.find(o => (o.value || '').toUpperCase() === 'FR' || (o.innerText || '').toLowerCase().includes('france'));
                        if (frOpt) frOpt.click();
                    }"""
                )
                await asyncio.sleep(0.3)
            tel = page.locator("#phone-number-input input[type='tel'], spl-phone-field input[type='tel'], input[type='tel']").first
            if await tel.count() > 0 and await tel.is_visible():
                cur = (await tel.input_value() or "").strip()
                if not cur or cur.startswith("+33") or len("".join(c for c in cur if c.isdigit())) < 9:
                    await tel.fill(raw_phone)
                    await tel.blur()
                    await asyncio.sleep(0.2)
        except Exception:
            pass

    async def _confirm_spl_dialog(self, page: Page) -> bool:
        """Clicks 'Oui'/'Yes'/'Supprimer'/'Delete'/'Confirm' in an open spl-dialog."""
        await asyncio.sleep(0.35)
        confirmed = bool(await page.evaluate(
            """() => {
                const dlg = document.querySelector('spl-dialog');
                if (!dlg) return false;
                const btns = [...dlg.querySelectorAll('spl-button, button')];
                const yes = btns.find(b => /^(oui|yes|supprimer|delete|confirm|confirmer)$/i.test((b.innerText || b.textContent || '').trim()));
                if (!yes) return false;
                const inner = yes.shadowRoot ? yes.shadowRoot.querySelector('button') : yes;
                if (inner) {
                    inner.click();
                    return true;
                }
                yes.click();
                return true;
            }"""
        ))
        if confirmed:
            await asyncio.sleep(0.45)
        return confirmed

    async def _cancel_open_edit_forms(self, page: Page) -> int:
        """Cancels any open oc-experience-edit-form / oc-education-edit-form so cards collapse."""
        cancelled = 0
        for _ in range(12):
            did = await page.evaluate(
                """() => {
                    const form = document.querySelector('oc-experience-edit-form, oc-education-edit-form');
                    if (!form) return false;
                    const cancelBtn = form.querySelector(
                        'spl-button[aria-label*="Annuler" i], spl-button[aria-label*="Cancel" i], ' +
                        'button[aria-label*="Annuler" i], button[aria-label*="Cancel" i]'
                    );
                    if (!cancelBtn) return false;
                    cancelBtn.scrollIntoView({block: 'center', behavior: 'instant'});
                    const inner = cancelBtn.shadowRoot ? cancelBtn.shadowRoot.querySelector('button') : cancelBtn;
                    if (inner) inner.click(); else cancelBtn.click();
                    return true;
                }"""
            )
            if not did:
                break
            cancelled += 1
            await asyncio.sleep(0.25)
        return cancelled

    async def _fill_spl_nested_input(self, page: Page, css_host_selector: str, value: str) -> bool:
        """Sets an input value inside a nested spl-autocomplete / spl-input / spl-date-field."""
        return bool(await page.evaluate(
            """({sel, val}) => {
                const host = document.querySelector(sel);
                if (!host) return false;
                function findInput(root) {
                    if (!root) return null;
                    const inp = root.querySelector('input');
                    if (inp && inp.type !== 'checkbox' && inp.type !== 'radio') return inp;
                    for (const el of root.querySelectorAll('*')) {
                        if (el.shadowRoot) {
                            const hit = findInput(el.shadowRoot);
                            if (hit) return hit;
                        }
                    }
                    return null;
                }
                const inp = findInput(host.shadowRoot || host);
                if (!inp) return false;
                inp.focus();
                inp.value = val;
                inp.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
                inp.dispatchEvent(new Event('change', {bubbles: true, composed: true}));
                inp.blur();
                return true;
            }""",
            {"sel": css_host_selector, "val": value},
        ))

    async def _fill_spl_autocomplete_pw(self, page: Page, selector: str, value: str) -> bool:
        """Fills a spl-autocomplete using Playwright .fill() and selects first dropdown option or Enter."""
        try:
            loc = page.locator(selector).first
            if await loc.count() == 0:
                return False
            await loc.scroll_into_view_if_needed()
            await loc.click()
            await loc.fill(value)
            await asyncio.sleep(0.8)
            opt = page.locator("[role='option']:visible, spl-menu-item:visible, spl-dropdown-item:visible").first
            if await opt.count() > 0:
                await opt.click()
                await asyncio.sleep(0.3)
            else:
                await loc.press("Enter")
                await asyncio.sleep(0.2)
            return True
        except Exception:
            return False

    async def _fill_spl_date_pw(self, page: Page, selector: str, date_str: str) -> bool:
        """Types a date string into a spl-date-field input[placeholder] using Playwright."""
        try:
            loc = page.locator(selector).first
            if await loc.count() == 0:
                return False
            await loc.scroll_into_view_if_needed()
            await loc.click()
            await loc.fill(date_str)
            await loc.press("Tab")
            await asyncio.sleep(0.3)
            return True
        except Exception:
            return False

    async def _ensure_min_entries(self, page: Page) -> None:
        """
        Adds 1 accurate experience and/or 1 accurate education entry ONLY when
        CV auto-parsing left 0 entries and the section has an 'Ajouter'/'Add' button.
        """
        # 1. Experience fallback
        if await page.locator("oc-experience-entry").count() == 0 or await page.locator("oc-experience-edit-form").count() > 0:
            if await page.locator("oc-experience-edit-form").count() == 0:
                await self._click_spl_button(
                    page,
                    "spl-button[aria-label*='expérience' i], spl-button[aria-label*='experience' i]",
                )
                await asyncio.sleep(0.5)
            if await page.locator("oc-experience-edit-form").count() > 0:
                await self._fill_spl_autocomplete_pw(page, "oc-experience-edit-form oc-job-title-autocomplete spl-autocomplete input", "Ingénieur Logiciel & IA")
                await self._fill_spl_autocomplete_pw(page, "oc-experience-edit-form oc-company-autocomplete spl-autocomplete input", "Ufinet")
                await self._fill_spl_date_pw(page, "oc-experience-edit-form spl-date-field[id^='exp-from-'] input[placeholder]", "01/01/2025")
                await self._fill_spl_date_pw(page, "oc-experience-edit-form spl-date-field[id^='exp-to-'] input[placeholder]", "01/01/2026")
                await asyncio.sleep(0.3)
                await self._click_spl_button(page, "oc-experience-edit-form spl-button[type='primary']")
                await asyncio.sleep(0.7)
                print(f"  [{self.ats_name}] Saved fallback experience entry (Ufinet)", flush=True)

        # 2. Education fallback
        if await page.locator("oc-education-entry").count() == 0 or await page.locator("oc-education-edit-form").count() > 0:
            if await page.locator("oc-education-edit-form").count() == 0:
                await self._click_spl_button(
                    page,
                    "spl-button[aria-label*='formation' i], spl-button[aria-label*='education' i]",
                )
                await asyncio.sleep(0.5)
            if await page.locator("oc-education-edit-form").count() > 0:
                school = self.candidate.get("school") or "ECE Paris"
                major = self.candidate.get("study_domain") or "Développement Web / Informatique"
                degree = self.candidate.get("highest_diploma") or "Bac +3 (Licence / Bachelor)"
                await self._fill_spl_autocomplete_pw(page, "oc-education-edit-form oc-institution-autocomplete spl-autocomplete input", school)
                try:
                    await page.locator("oc-education-edit-form spl-input[id^='edu-major-'] input").first.fill(major)
                    await page.locator("oc-education-edit-form spl-input[id^='edu-degree-'] input").first.fill(degree)
                except Exception:
                    pass
                await self._fill_spl_date_pw(page, "oc-education-edit-form spl-date-field[id^='edu-from-'] input[placeholder]", "01/09/2023")
                # Check "Établissement scolaire actuel" since Javier is currently enrolled
                await page.evaluate(
                    """() => {
                        const cb = document.querySelector('oc-education-edit-form spl-checkbox');
                        const inp = cb?.shadowRoot?.querySelector('input[type="checkbox"]');
                        if (inp && !inp.checked) inp.click();
                    }"""
                )
                await asyncio.sleep(0.3)
                await self._click_spl_button(page, "oc-education-edit-form spl-button[type='primary']")
                await asyncio.sleep(0.7)
                print(f"  [{self.ats_name}] Saved fallback education entry ({school})", flush=True)

    async def _cleanup_bad_education_entries(self, page: Page) -> int:
        """Removes only clearly empty or hallucinated (candidate name as school) education entries."""
        first = (self.candidate.get("first_name") or "").split()[0].lower()
        last = (self.candidate.get("last_name") or "").split()[0].lower()
        removed = 0
        for _ in range(6):
            info = await page.evaluate(
                """({first, last}) => {
                    const entries = [...document.querySelectorAll('oc-education-entry')];
                    if (entries.length === 0) return null;
                    for (let i = entries.length - 1; i >= 0; i--) {
                        const el = entries[i];
                        const txt = (el.innerText || '').trim().toLowerCase();
                        const hasRealSchool = /ece|omnes|universit|école|ecole|school|institut|college|polytech|sorbonne|central|epita|insa|ens/i.test(txt);
                        const isHallucinatedName = first && last && txt.includes(first) && txt.includes(last) && !hasRealSchool;
                        const isEmpty = txt.length === 0;
                        if (isEmpty || (isHallucinatedName && entries.length > 1)) {
                            const del = el.querySelector('spl-button[data-test="education-entry-delete"]');
                            if (!del) continue;
                            del.scrollIntoView({block: 'center', behavior: 'instant'});
                            const inner = del.shadowRoot ? del.shadowRoot.querySelector('button') : del;
                            if (inner) inner.click(); else del.click();
                            return txt.slice(0, 80) || '<empty>';
                        }
                    }
                    return null;
                }""",
                {"first": first, "last": last},
            )
            if not info:
                break
            if await self._confirm_spl_dialog(page):
                removed += 1
                print(f"  [{self.ats_name}] Removed bogus/empty education entry: {info!r}", flush=True)
            else:
                break
        return removed

    async def _cleanup_invalid_open_experience_entries(self, page: Page) -> int:
        """
        Deletes ONLY auto-parsed experience entries whose edit form SmartRecruiters
        keeps open due to missing required title/company/start-date.
        Never deletes valid closed experience entries.
        """
        removed = 0
        for _ in range(10):
            bad_indices: List[int] = await page.evaluate(
                """() => {
                    const entries = [...document.querySelectorAll('oc-experience-entry')];
                    const idxs = [];
                    entries.forEach((el, i) => {
                        const form = el.querySelector('oc-experience-edit-form');
                        if (!form) return;
                        const titleEl = form.querySelector('oc-job-title-autocomplete spl-input');
                        const compEl = form.querySelector('oc-company-autocomplete spl-input');
                        const dateFields = [...form.querySelectorAll('spl-date-field')];
                        const startVal = dateFields[0] ? (dateFields[0].value || '').toString().trim() : '';
                        const titleVal = (titleEl?.shadowRoot?.querySelector('input')?.value || titleEl?.value || '').trim();
                        const compVal = (compEl?.shadowRoot?.querySelector('input')?.value || compEl?.value || '').trim();
                        if (!titleVal || !compVal || !startVal) {
                            idxs.push(i);
                        }
                    });
                    return idxs;
                }"""
            )
            if not bad_indices:
                break

            # Cancel open forms so delete buttons appear on the cards
            await self._cancel_open_edit_forms(page)
            await asyncio.sleep(0.3)

            # Delete only the last invalid index (so earlier indices stay stable)
            target_idx = bad_indices[-1]
            deleted_label = await page.evaluate(
                """(idx) => {
                    const entries = [...document.querySelectorAll('oc-experience-entry')];
                    if (entries.length <= 1) return null; // preserve at least 1 entry
                    const el = entries[idx];
                    if (!el) return null;
                    const del = el.querySelector('spl-button[data-test="experience-entry-delete"]');
                    if (!del) return null;
                    const label = (el.innerText || '').trim().slice(0, 80);
                    del.scrollIntoView({block: 'center', behavior: 'instant'});
                    const inner = del.shadowRoot ? del.shadowRoot.querySelector('button') : del;
                    if (inner) inner.click(); else del.click();
                    return label || '<empty>';
                }""",
                target_idx,
            )
            if not deleted_label:
                break
            if await self._confirm_spl_dialog(page):
                removed += 1
                print(f"  [{self.ats_name}] Removed incomplete auto-parsed experience entry #{target_idx + 1}: {deleted_label!r}", flush=True)
            else:
                break
        return removed

    async def _extract_validation_errors(self, page: Page) -> List[str]:
        """Collects validation errors across light DOM and nested Shadow DOM roots."""
        try:
            errs = await page.evaluate(
                """() => {
                    const out = [];
                    const seen = new Set();
                    function push(txt) {
                        const t = (txt || '').trim().replace(/\\s+/g, ' ');
                        if (t && t.length < 220 && !seen.has(t)) {
                            seen.add(t);
                            out.push(t);
                        }
                    }
                    function walk(root) {
                        for (const el of root.querySelectorAll('spl-error-message, [role="alert"], .validation-summary li')) {
                            push(el.innerText || el.textContent);
                        }
                        for (const el of root.querySelectorAll('[aria-invalid="true"], [invalid]')) {
                            const errAttr = el.getAttribute('error') || el.getAttribute('error-message') || '';
                            const lbl = el.getAttribute('label') || el.getAttribute('aria-label') || '';
                            if (errAttr) push(lbl ? `${lbl}: ${errAttr}` : errAttr);
                            else if (lbl) push(`Invalid field: ${lbl}`);
                        }
                        for (const el of root.querySelectorAll('*')) {
                            if (el.shadowRoot) walk(el.shadowRoot);
                        }
                    }
                    walk(document);
                    return out;
                }"""
            )
            return errs[:10]
        except Exception:
            return []

    async def _check_consent_checkboxes(self, page: Page) -> None:
        """Checks ONLY privacy/policy/GDPR/consent checkboxes — never work-experience checkboxes."""
        await page.evaluate(
            """() => {
                function checkIfConsent(cb, contextText) {
                    const input = cb.shadowRoot ? cb.shadowRoot.querySelector('input[type="checkbox"]') : cb.querySelector?.('input[type="checkbox"]');
                    if (!input || input.checked) return false;
                    const txt = (contextText || cb.innerText || cb.textContent || '').toLowerCase();
                    const isConsent = /confidentialit|privacy|données|donnees|data|gdpr|rgpd|politique|policy|traitement|stockage|consent|autorisez|accepte|acknowledge|termes|conditions|terms/.test(txt);
                    if (!isConsent) return false;
                    cb.scrollIntoView({block: 'center', behavior: 'instant'});
                    input.click();
                    return true;
                }

                // 1. Standard SmartRecruiters consent section
                for (const cb of document.querySelectorAll('oc-consent spl-checkbox, oc-consent-decisions spl-checkbox, [data-test="consent-box"]')) {
                    const input = cb.shadowRoot ? cb.shadowRoot.querySelector('input[type="checkbox"]') : cb.querySelector?.('input[type="checkbox"]');
                    if (input && !input.checked) {
                        cb.scrollIntoView({block: 'center', behavior: 'instant'});
                        input.click();
                    }
                }

                // 2. Consent checkboxes inside sr-screening-questions-form shadowRoot
                const sq = document.querySelector('sr-screening-questions-form');
                if (sq && sq.shadowRoot) {
                    for (const cb of sq.shadowRoot.querySelectorAll('spl-checkbox')) {
                        checkIfConsent(cb, cb.innerText || cb.textContent || '');
                    }
                }
            }"""
        )

    def _clean_text(self, text: str) -> str:
        """Strips invisible zero-width characters rejected by SmartRecruiters validation."""
        if not text:
            return text
        return re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)

    async def _sanitize_invisible_chars(self, page: Page) -> int:
        """Removes zero-width characters from all inputs/textareas (including nested Shadow DOM)."""
        return int(await page.evaluate(
            r"""() => {
                const re = /[\u200b\u200c\u200d\ufeff]/g;
                let count = 0;
                function walk(root) {
                    if (!root) return;
                    for (const el of root.querySelectorAll('input, textarea')) {
                        if (el.type === 'file' || el.type === 'checkbox' || el.type === 'radio') continue;
                        const v = el.value || '';
                        if (re.test(v)) {
                            el.value = v.replace(/[\u200b\u200c\u200d\ufeff]/g, '');
                            el.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
                            el.dispatchEvent(new Event('change', {bubbles: true, composed: true}));
                            count++;
                        }
                    }
                    for (const el of root.querySelectorAll('*')) {
                        if (el.shadowRoot) walk(el.shadowRoot);
                    }
                }
                walk(document);
                return count;
            }"""
        ))

    def _option_candidates(self, target: str) -> List[str]:
        """Builds prioritized match tokens (e.g. 'C1 (Courant)' -> ['c1 (courant)', 'courant', 'c1'])."""
        raw = (target or "").strip().lower()
        if not raw:
            return []
        tokens = [raw]
        # Extract parenthetical and non-parenthetical parts
        import re
        for m in re.findall(r"\(([^)]+)\)", raw):
            t = m.strip()
            if t and t not in tokens:
                tokens.append(t)
        base = re.sub(r"\([^)]*\)", "", raw).strip()
        if base and base not in tokens:
            tokens.append(base)
        # Common bilingual synonyms for language proficiency
        if any(k in raw for k in ("courant", "fluent", "c1")):
            for syn in ("courant", "fluent", "avancé", "avance", "advanced", "c1", "professionnel", "professional"):
                if syn not in tokens:
                    tokens.append(syn)
        elif any(k in raw for k in ("natif", "native", "maternel")):
            for syn in ("natif", "native", "langue maternelle", "bilingue", "bilingual", "c2"):
                if syn not in tokens:
                    tokens.append(syn)
        return tokens

    async def _select_spl_autocomplete_option(self, page: Page, question_id: str, option_text: str) -> bool:
        """Selects an option inside a screening spl-autocomplete by piercing nested Shadow DOM."""
        tokens = self._option_candidates(option_text)
        if not tokens:
            return False
        try:
            opened = await page.evaluate(
                """(qid) => {
                    const sq = document.querySelector('sr-screening-questions-form');
                    if (!sq || !sq.shadowRoot) return false;
                    const ac = sq.shadowRoot.querySelector(`#question_${qid}, spl-autocomplete[id*="${qid}"]`);
                    if (!ac) return false;
                    ac.scrollIntoView({block: 'center', behavior: 'instant'});
                    function findInput(root) {
                        if (!root) return null;
                        const inp = root.querySelector('input');
                        if (inp) return inp;
                        for (const el of root.querySelectorAll('*')) {
                            if (el.shadowRoot) {
                                const hit = findInput(el.shadowRoot);
                                if (hit) return hit;
                            }
                        }
                        return null;
                    }
                    const inp = findInput(ac.shadowRoot);
                    if (!inp) return false;
                    inp.focus();
                    inp.click();
                    return true;
                }""",
                question_id,
            )
            if not opened:
                return False
            await asyncio.sleep(0.5)
            clicked = await page.evaluate(
                """({qid, tokens}) => {
                    const sq = document.querySelector('sr-screening-questions-form');
                    if (!sq || !sq.shadowRoot) return false;
                    const ac = sq.shadowRoot.querySelector(`#question_${qid}, spl-autocomplete[id*="${qid}"]`);
                    if (!ac) return false;
                    const candidates = [];
                    function collect(root) {
                        if (!root) return;
                        for (const el of root.querySelectorAll('[role="option"], spl-menu-item, spl-autocomplete-option, spl-dropdown-item, li, button')) {
                            const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                            if (txt) candidates.push({el, txt});
                        }
                        for (const el of root.querySelectorAll('*')) {
                            if (el.shadowRoot) collect(el.shadowRoot);
                        }
                    }
                    collect(ac.shadowRoot);
                    let hit = null;
                    for (const tgt of tokens) {
                        hit = candidates.find(c => c.txt === tgt) || candidates.find(c => c.txt.includes(tgt));
                        if (hit) break;
                    }
                    if (hit) {
                        hit.el.click();
                        return hit.txt;
                    }
                    return false;
                }""",
                {"qid": question_id, "tokens": tokens},
            )
            if clicked:
                await asyncio.sleep(0.3)
            return bool(clicked)
        except Exception:
            return False

    async def _handle_screening_step(self, page: Page, job: Dict[str, Any], is_student: bool) -> List[str]:
        """
        Inspects sr-screening-questions-form definition + shadowRoot, checks consent boxes,
        fills only known/safe candidate profile answers, and returns unmatched required labels.
        """
        unmatched_required: List[str] = []
        await self._check_consent_checkboxes(page)

        raw_def = await page.evaluate(
            """() => {
                const el = document.querySelector('sr-screening-questions-form');
                return el ? el.getAttribute('definition') : null;
            }"""
        )
        if not raw_def:
            return unmatched_required

        try:
            definition = json.loads(raw_def)
        except Exception:
            return unmatched_required

        for q in definition.get("questions", []):
            qid = q.get("id", "")
            qtype = (q.get("type") or "").lower()
            label = (q.get("label") or "").strip()
            lbl_low = label.lower()
            required = bool(q.get("required"))
            options = [
                v.get("label", "")
                for v in (q.get("questionsFields", [{}])[0].get("questionsFieldValues", []) if q.get("questionsFields") else [])
                if v.get("label")
            ]

            if qtype in ("info", "checkbox"):
                # Consent checkboxes already handled by _check_consent_checkboxes
                continue

            # NEVER default visa / sponsorship / work authorization to "No"
            if any(k in lbl_low for k in ("visa", "sponsor", "work permit", "autorisation de travail", "titre de séjour", "titre de sejour", "sponsorship", "work authorization")):
                print(f"  [{self.ats_name}] Preserving visa/sponsorship question for review: {label[:90]!r}", flush=True)
                if required:
                    unmatched_required.append(label[:90])
                continue

            if qtype == "radio":
                if any(k in lbl_low for k in ("handicap", "rqth", "disability")):
                    rqth_val = (self.candidate.get("rqth") or "").strip().lower()
                    if rqth_val in ("non", "no", "oui", "yes"):
                        clicked = await page.evaluate(
                            """({qid, target}) => {
                                const sq = document.querySelector('sr-screening-questions-form');
                                if (!sq || !sq.shadowRoot) return false;
                                const grp = sq.shadowRoot.querySelector(`[id*="${qid}"], [name*="${qid}"]`);
                                if (!grp) return false;
                                const radios = [...grp.querySelectorAll('spl-radio, [role="radio"], input[type="radio"]')];
                                const hit = radios.find(r => (r.innerText || r.textContent || r.value || '').toLowerCase().includes(target));
                                if (hit) {
                                    const inp = hit.shadowRoot?.querySelector('input') || hit;
                                    inp.click();
                                    return true;
                                }
                                return false;
                            }""",
                            {"qid": qid, "target": rqth_val},
                        )
                        if clicked:
                            continue
                if required:
                    print(f"  [{self.ats_name}] Unmatched required radio: {label[:90]!r} options={options}", flush=True)
                    unmatched_required.append(label[:90])
                continue

            if qtype == "select":
                # RQTH / disability status from candidate profile
                if any(k in lbl_low for k in ("handicap", "rqth", "disability")):
                    rqth_val = (self.candidate.get("rqth") or "").strip().lower()
                    matched = False
                    if rqth_val in ("non", "no"):
                        for candidate_tok in ("non", "no", "je ne suis pas reconnu", "ne suis pas", "pas reconnu"):
                            if await self._select_spl_autocomplete_option(page, qid, candidate_tok):
                                matched = True
                                break
                    elif rqth_val in ("oui", "yes"):
                        for candidate_tok in ("oui", "yes", "je suis reconnu", "reconnu(e) comme travailleur"):
                            if await self._select_spl_autocomplete_option(page, qid, candidate_tok):
                                matched = True
                                break
                    elif rqth_val:
                        matched = await self._select_spl_autocomplete_option(page, qid, rqth_val)
                    if not matched and required:
                        unmatched_required.append(label[:90])
                    continue

                # French level only if explicitly provided in candidate profile
                if any(k in lbl_low for k in ("français", "francais", "french")):
                    fr_val = (self.candidate.get("french_level") or "").strip()
                    matched = await self._select_spl_autocomplete_option(page, qid, fr_val) if fr_val else False
                    if not matched and required:
                        unmatched_required.append(label[:90])
                    continue

                # English level only if explicitly provided in candidate profile
                if any(k in lbl_low for k in ("anglais", "english")):
                    en_val = (self.candidate.get("english_level") or "").strip()
                    matched = await self._select_spl_autocomplete_option(page, qid, en_val) if en_val else False
                    if not matched and required:
                        unmatched_required.append(label[:90])
                    continue

                # Spanish level only if explicitly provided in candidate profile
                if any(k in lbl_low for k in ("espagnol", "spanish")):
                    es_val = (self.candidate.get("spanish_level") or "").strip()
                    matched = await self._select_spl_autocomplete_option(page, qid, es_val) if es_val else False
                    if not matched and required:
                        unmatched_required.append(label[:90])
                    continue

                # Gender / diversity optional questions: skip unless explicitly in profile
                if required:
                    print(f"  [{self.ats_name}] Unmatched required select: {label[:90]!r} options={options}", flush=True)
                    unmatched_required.append(label[:90])
                continue

            if qtype in ("text", "textarea", "number", "input"):
                val: Optional[str] = None
                if "linkedin" in lbl_low:
                    val = self.candidate.get("linkedin") or "https://www.linkedin.com/in/xvimnt"
                elif "github" in lbl_low or "portfolio" in lbl_low or "website" in lbl_low or "site web" in lbl_low:
                    val = self.candidate.get("github") or "https://github.com/xvimnt"
                elif "city" in lbl_low or "ville" in lbl_low:
                    val = self.candidate.get("city")
                elif any(k in lbl_low for k in ("salary", "salaire", "salarial", "prétention", "pretention", "compensation", "rémun", "gratification")):
                    val = self._salary_answer(job, is_student)
                elif any(k in lbl_low for k in ("start", "disponib", "notice", "préavis", "when")):
                    val = self.candidate.get("availability")

                if val:
                    await page.evaluate(
                        """({qid, val}) => {
                            const sq = document.querySelector('sr-screening-questions-form');
                            if (!sq || !sq.shadowRoot) return;
                            const host = sq.shadowRoot.querySelector(`#question_${qid}, [id*="${qid}"]`);
                            if (!host) return;
                            const inp = host.shadowRoot ? host.shadowRoot.querySelector('input, textarea') : host;
                            if (inp && !inp.value) {
                                inp.value = val;
                                inp.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
                                inp.dispatchEvent(new Event('change', {bubbles: true, composed: true}));
                            }
                        }""",
                        {"qid": qid, "val": val},
                    )
                elif required:
                    print(f"  [{self.ats_name}] Skipping unmatched required text question: {label[:90]!r}", flush=True)
                    unmatched_required.append(label[:90])

        return unmatched_required

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(2)

            # Accept cookies
            try:
                accept_btn = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter')").first
                if await accept_btn.count() > 0:
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            if await self._has_captcha(page):
                print(f"[{self.ats_name}] DataDome captcha challenge detected.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {page.url}"

            # Find apply link only if not already on oneclick-ui form
            target_url = page.url if "/oneclick-ui/" in page.url.lower() else None
            if "/oneclick-ui/" not in page.url.lower():
                apply_btn = page.locator(
                    "a#st-apply, a[href*='oneclick-ui'], "
                    "a:has-text('Je suis intéressé'), button:has-text('Je suis intéressé'), "
                    "a:has-text(\"I'm interested\"), button:has-text(\"I'm interested\")"
                ).first
                try:
                    await apply_btn.wait_for(state="attached", timeout=6000)
                except Exception:
                    pass
                if await apply_btn.count() == 0:
                    return False, "Apply button not found on SmartRecruiters landing page"

                target_url = await apply_btn.get_attribute("href")
                await apply_btn.click()
                await asyncio.sleep(5)

            if await self._has_captcha(page):
                print(f"[{self.ats_name}] DataDome captcha challenge detected on oneclick-ui form.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

            page_title = await page.title()
            is_student = self._is_student_track(job, page.url, page_title)

            for step in range(4):
                if await self._has_captcha(page):
                    return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

                if "/success" in page.url.lower():
                    return True, f"Application Submitted & Confirmed on SmartRecruiters ({page.url})"
                if "/expired" in page.url.lower():
                    return False, f"SmartRecruiters job expired ({page.url})"

                on_screening = "/screening" in page.url.lower() or await page.locator("sr-screening-questions-form").count() > 0

                if not on_screening:
                    # Step 1: Upload CV once if not already uploaded
                    if step == 0 and self.cv_path.exists():
                        cv_inp = page.locator("spl-dropzone input[type='file'], oc-resume-upload input[type='file']").first
                        if await cv_inp.count() == 0:
                            for f_inp in await page.locator("input[type='file']").all():
                                accept = (await f_inp.get_attribute("accept") or "").lower()
                                if "image" not in accept:
                                    cv_inp = f_inp
                                    break
                        if await cv_inp.count() > 0:
                            await cv_inp.set_input_files(str(self.cv_path))
                            await asyncio.sleep(3)

                    # Fill personal information fields (handle spl-phone-field +33 country select explicitly)
                    raw_phone = (self.candidate.get("phone_local") or self.candidate.get("phone") or "").strip()
                    if raw_phone.startswith("+33"):
                        raw_phone = "0" + raw_phone[3:].strip()
                    await self._fill_phone_field(page, raw_phone)
                    field_map = [
                        ("#first-name-input input, input[name*='first_name'], input[id*='first-name']", self.candidate["first_name"]),
                        ("#last-name-input input, input[name*='last_name'], input[id*='last-name']", self.candidate["last_name"]),
                        ("#email-input input, input[name='email'], input[type='email']", self.candidate["email"]),
                        ("#confirm-email-input input", self.candidate["email"]),
                        ("#location-input input, oc-location-autocomplete spl-autocomplete input", f"{self.candidate['city']}, {self.candidate['country']}"),
                    ]
                    for sel, val in field_map:
                        try:
                            loc = page.locator(sel).first
                            if await loc.count() > 0 and await loc.is_visible():
                                cur = (await loc.input_value() or "").strip()
                                is_phone_field = "phone" in sel or "tel" in sel
                                needs_phone_fix = is_phone_field and (cur.startswith("+33") or len("".join(c for c in cur if c.isdigit())) < 9)
                                if not cur or needs_phone_fix:
                                    await loc.fill(val)
                                    if "location" in sel or "autocomplete" in sel:
                                        await asyncio.sleep(1)
                                        opt = page.locator("[role='option']:visible, spl-menu-item:visible").first
                                        if await opt.count() > 0:
                                            await opt.click()
                        except Exception:
                            pass

                    # LinkedIn / website optional fields if empty
                    for sel, val in [
                        ("#linkedin-input input", self.candidate.get("linkedin") or ""),
                        ("#website-input input", self.candidate.get("github") or ""),
                    ]:
                        if not val:
                            continue
                        try:
                            loc = page.locator(sel).first
                            if await loc.count() > 0 and await loc.is_visible():
                                if not (await loc.input_value()).strip():
                                    await loc.fill(val)
                        except Exception:
                            pass

                    # Message to hiring manager (only if cover_letter_text provided and empty)
                    if cover_letter_text:
                        clean_cl = self._clean_text(cover_letter_text)
                        try:
                            msg_box = page.locator("#hiring-manager-message-input textarea, oc-hiring-manager-message textarea").first
                            if await msg_box.count() > 0 and not (await msg_box.input_value()).strip():
                                await msg_box.fill(clean_cl)
                        except Exception:
                            pass

                    # Sanitize invisible zero-width characters from all inputs/textareas (e.g. \u200b)
                    sanitized = await self._sanitize_invisible_chars(page)
                    if sanitized > 0:
                        print(f"  [{self.ats_name}] Sanitized zero-width chars from {sanitized} field(s)", flush=True)

                    # Check ONLY consent checkboxes on Step 1 (never experience "current job" checkboxes)
                    await self._check_consent_checkboxes(page)

                    # Clean up auto-parsed hallucinated education entries & invalid open experience forms
                    await self._cleanup_bad_education_entries(page)
                    await self._cleanup_invalid_open_experience_entries(page)
                    await self._cancel_open_edit_forms(page)

                    # Click Next / Suivant using inner shadow button
                    prev_url = page.url
                    clicked_next = await self._click_spl_button(
                        page,
                        "[data-test='footer-next'] spl-button, oc-nav-first-page spl-button[type='primary']",
                    )
                    if clicked_next:
                        await asyncio.sleep(3)
                        # If SmartRecruiters re-opened invalid auto-parsed experience forms, clean them and retry once
                        if page.url == prev_url and await page.locator("oc-experience-edit-form").count() > 0:
                            removed = await self._cleanup_invalid_open_experience_entries(page)
                            if removed > 0:
                                await self._click_spl_button(
                                    page,
                                    "[data-test='footer-next'] spl-button, oc-nav-first-page spl-button[type='primary']",
                                )
                                await asyncio.sleep(3)
                        # If Step 1 explicitly requires at least 1 experience or education entry and 0 exist, add fallback
                        if page.url == prev_url and await page.locator("sr-screening-questions-form").count() == 0:
                            errs_check = await self._extract_validation_errors(page)
                            joined = " ".join(errs_check).lower()
                            if ("au moins une" in joined or "at least one" in joined) and (
                                await page.locator("oc-experience-entry").count() == 0
                                or await page.locator("oc-education-entry").count() == 0
                            ):
                                await self._ensure_min_entries(page)
                                await self._click_spl_button(
                                    page,
                                    "[data-test='footer-next'] spl-button, oc-nav-first-page spl-button[type='primary']",
                                )
                                await asyncio.sleep(3)
                        if page.url != prev_url or await page.locator("sr-screening-questions-form").count() > 0:
                            continue
                        errs = await self._extract_validation_errors(page)
                        if errs:
                            print(f"[{self.ats_name}] Step 1 validation errors: {errs[:5]}", flush=True)
                            return False, f"SmartRecruiters Step 1 validation blocked: {'; '.join(errs[:3])}"
                        continue

                # Step 2: /screening
                unmatched_req = await self._handle_screening_step(page, job, is_student)
                if unmatched_req:
                    return False, f"SmartRecruiters screening requires manual input: {'; '.join(unmatched_req[:3])} (URL: {page.url})"

                await asyncio.sleep(1)
                if await self._has_captcha(page):
                    return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

                submitted = await self._click_spl_button(
                    page,
                    "[data-test='footer-submit'] spl-button, oc-nav-screening-questions spl-button[type='primary']",
                )
                if submitted:
                    await asyncio.sleep(6)
                    if "/success" in page.url.lower():
                        return True, f"Application Submitted & Confirmed on SmartRecruiters ({page.url})"
                    body = (await page.inner_text("body")).lower()
                    if any(k in body for k in ["merci", "thank you", "candidature a bien été", "application submitted", "successfully submitted"]):
                        return True, "Application Submitted & Confirmed on SmartRecruiters"
                    errs = await self._extract_validation_errors(page)
                    if errs:
                        print(f"[{self.ats_name}] Submit validation errors: {errs[:5]}", flush=True)
                        return False, f"SmartRecruiters submit validation errors: {'; '.join(errs[:3])}"
                break

            if "/success" in page.url.lower():
                return True, f"Application Submitted & Confirmed on SmartRecruiters ({page.url})"
            return False, f"SmartRecruiters form could not be submitted automatically (URL: {page.url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
