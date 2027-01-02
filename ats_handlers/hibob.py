"""
Standalone ATS Handler for HiBob Careers (*.careers.hibob.com).
Inherits from BaseATSHandler. Does not modify registry.py.
"""

from pathlib import Path
from typing import Any, Dict, Tuple
from playwright.async_api import Page

from .base_handler import BaseATSHandler
from .blocker_detector import detect_blocker


class HiBobHandler(BaseATSHandler):
    ats_name: str = "hibob"
    domains: list = ["careers.hibob.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        d = (domain or "").lower()
        return d.endswith(".careers.hibob.com") or d == "careers.hibob.com"

    async def apply(
        self,
        page: Page,
        job: Dict[str, Any],
        cover_letter_text: str = "",
        dry_run: bool = False,
    ) -> Tuple[bool, str]:
        target_url = job.get("target_url") or job.get("url") or ""
        if not target_url:
            return False, "Missing target URL"

        await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2500)

        blocker = await detect_blocker(page)
        if blocker["kind"] != "form_actionable":
            return False, f"Blocked ({blocker['kind']}): {blocker['reason']}"

        # Navigate to /apply tab if not already on the application form
        fn_loc = page.locator("input[name='/candidate/firstName']").first
        if await fn_loc.count() == 0:
            app_tab = page.locator(
                "[role='tab']:has-text('Application'), [role='tab']:has-text('Candidature'), "
                "button:has-text('Application'), button:has-text('Candidature'), "
                "a:has-text('Application'), a:has-text('Candidature'), "
                "span:text-is('Application'), span:text-is('Candidature')"
            ).first
            if await app_tab.count() > 0:
                await app_tab.click()
                await page.wait_for_timeout(2000)

        await fn_loc.wait_for(state="visible", timeout=10000)

        post_nav_blocker = await detect_blocker(page)
        if post_nav_blocker["kind"] != "form_actionable":
            return False, f"Blocked on apply tab ({post_nav_blocker['kind']}): {post_nav_blocker['reason']}"

        first_name = self.candidate.get("first_name", "")
        last_name = self.candidate.get("last_name", "")
        email = self.candidate.get("email", "")
        phone = self.candidate.get("phone") or self.candidate.get("phone_local", "")

        await fn_loc.fill(first_name)
        await page.locator("input[name='/candidate/lastName']").first.fill(last_name)
        await page.locator("input[name='/candidate/email']").first.fill(email)

        phone_loc = page.locator("input[name='/candidate/phone']").first
        if await phone_loc.count() > 0:
            await phone_loc.fill(phone)

        # Upload CV via file input or "Add file" chooser button
        cv_attached = False
        if self.cv_path and Path(self.cv_path).exists():
            file_inputs = page.locator("input[type='file']")
            if await file_inputs.count() > 0:
                await file_inputs.first.set_input_files(str(self.cv_path))
                cv_attached = True
                await page.wait_for_timeout(1000)
            else:
                add_file_btn = page.locator(
                    "careers-ui-upload-document-control button"
                ).first
                if await add_file_btn.count() > 0:
                    try:
                        await add_file_btn.scroll_into_view_if_needed()
                        async with page.expect_file_chooser(timeout=8000) as fc_info:
                            await add_file_btn.click()
                        fc = await fc_info.value
                        await fc.set_files(str(self.cv_path))
                        cv_attached = True
                        await page.wait_for_timeout(1500)
                    except Exception:
                        pass

        # Optional social links
        for sel, key in (
            ("input[name='/candidate/socialMediaLinkedIn']", "linkedin"),
            ("input[name='/candidate/socialMediaGitHub']", "github"),
        ):
            loc = page.locator(sel).first
            if await loc.count() > 0 and self.candidate.get(key):
                if not (await loc.input_value()).strip():
                    await loc.fill(self.candidate[key])

        # Desired salary + currency (both required on some FR HiBob portals like leboncoin)
        sal_loc = page.locator("input[name='bsiss-/application/desiredSalary']").first
        if await sal_loc.count() > 0:
            if not (await sal_loc.input_value()).strip():
                await sal_loc.fill("65000")
            try:
                cur_sel = page.locator("b-single-select").first
                if await cur_sel.count() > 0 and await cur_sel.is_visible():
                    cur_txt = (await cur_sel.inner_text()).strip()
                    if "EUR" not in cur_txt and "€" not in cur_txt:
                        await cur_sel.scroll_into_view_if_needed()
                        await cur_sel.click()
                        await page.wait_for_timeout(600)
                        search_inp = page.locator(".cdk-overlay-container input:visible").first
                        if await search_inp.count() > 0:
                            await search_inp.fill("EUR")
                            await page.wait_for_timeout(400)
                        eur_opt = page.locator(".cdk-overlay-container .option-select:has-text('EUR')").first
                        if await eur_opt.count() > 0:
                            await eur_opt.click()
                            await page.wait_for_timeout(300)
                        else:
                            await page.keyboard.press("Escape")
            except Exception:
                pass

        # Multi-select Languages (truthfully EN/FR/ES only; must click "Appliquer"/"Apply")
        try:
            lang_sel = page.locator("b-multi-select:has-text('Langues'), b-multi-select:has-text('Language')").first
            if await lang_sel.count() > 0 and await lang_sel.is_visible():
                await lang_sel.scroll_into_view_if_needed()
                await lang_sel.click()
                await page.wait_for_timeout(700)
                for target_lang in ("Français", "Anglais", "French", "English"):
                    opt = page.locator(f".cdk-overlay-container span:text-is('{target_lang}')").first
                    if await opt.count() > 0 and await opt.is_visible():
                        try:
                            await opt.click()
                            await page.wait_for_timeout(200)
                        except Exception:
                            pass
                apply_btn = page.locator(".cdk-overlay-container button:has-text('Appliquer'), .cdk-overlay-container button:has-text('Apply')").first
                if await apply_btn.count() > 0:
                    await apply_btn.click()
                    await page.wait_for_timeout(400)
                else:
                    await page.keyboard.press("Escape")
        except Exception:
            pass

        # Single-select Availability (Disponibilité)
        try:
            dispo_sel = page.locator("b-single-select:has-text('Disponibilit'), b-single-select:has-text('Availability')").first
            if await dispo_sel.count() > 0 and await dispo_sel.is_visible():
                await dispo_sel.scroll_into_view_if_needed()
                await dispo_sel.click()
                await page.wait_for_timeout(700)
                for pref in ("Préavis de 3 mois", "3 mois", "Préavis de 1 mois", "1 mois", "Immédiatement", "3 months", "1 month"):
                    opt = page.locator(f".cdk-overlay-container span:has-text('{pref}')").first
                    if await opt.count() > 0 and await opt.is_visible():
                        await opt.click()
                        await page.wait_for_timeout(300)
                        break
                else:
                    await page.keyboard.press("Escape")
        except Exception:
            pass

        # Answer legal right to work radio question if present
        has_permit = str(self.candidate.get("has_residence_permit", "Oui")).lower() in ("oui", "yes", "true", "1")
        try:
            radios = page.locator("input[type='radio']")
            if await radios.count() >= 2:
                q_text = await page.evaluate("""() => {
                    const r = document.querySelector("input[type='radio']");
                    let n = r;
                    for (let i = 0; i < 6 && n; i++) n = n.parentElement;
                    return n ? n.innerText.toLowerCase() : '';
                }""")
                if "legal right to work" in q_text or "authorized to work" in q_text:
                    label_choice = "Yes" if has_permit else "No"
                    choice_loc = page.locator(f"label:has-text('{label_choice}')").first
                    if await choice_loc.count() > 0:
                        await choice_loc.click(force=True)
        except Exception:
            pass

        # Fill required open-text question(s) (e.g. French language proficiency)
        textareas = page.locator("textarea[required], textarea[name^='/question/']")
        for i in range(await textareas.count()):
            ta = textareas.nth(i)
            val = await ta.input_value()
            if val.strip():
                continue
            q_label = await ta.evaluate("""el => {
                const l = el.id ? document.querySelector(`label[for="${CSS.escape(el.id)}"]`) : null;
                return (l ? l.innerText : (el.getAttribute('aria-label') || '')).toLowerCase();
            }""")
            if "french" in q_label or "français" in q_label:
                await ta.fill("Intermediate / professional working proficiency (B2) in French, fluent in English, native Spanish.")
            elif cover_letter_text:
                await ta.fill(cover_letter_text[:1000])

        # Consent checkbox
        consent = page.locator("input#initialConsent, input[name='initialConsent']").first
        if await consent.count() > 0 and not await consent.is_checked():
            await consent.check(force=True)

        submit_btn = page.locator(
            "button#apply-to-job-btn, button[data-testid='apply-to-job-btn'], button:has-text('Apply'), button:has-text('Postuler')"
        ).last
        if await submit_btn.count() == 0:
            return False, "Apply submit button not found on HiBob form"

        # Surface unanswered radio groups instead of submitting blindly into silent validation errors
        unanswered_radios = await page.evaluate("""() => {
            const byName = {};
            for (const r of document.querySelectorAll("input[type='radio']")) {
                const k = r.name || r.id;
                if (!byName[k]) byName[k] = { checked: false, el: r };
                if (r.checked) byName[k].checked = true;
            }
            const missing = [];
            for (const [k, v] of Object.entries(byName)) {
                if (!v.checked) {
                    let p = v.el;
                    for (let i = 0; i < 8 && p.parentElement; i++) {
                        p = p.parentElement;
                        if ((p.innerText || '').length > 20) break;
                    }
                    missing.push((p.innerText || k).replace(/\\s+/g, ' ').slice(0, 120));
                }
            }
            return missing;
        }""")
        if unanswered_radios and not dry_run:
            return False, f"Unanswered radio question(s) on HiBob form: {'; '.join(unanswered_radios)}"

        if dry_run:
            is_enabled = await submit_btn.is_enabled()
            extra = f", unanswered_radios={len(unanswered_radios)}" if unanswered_radios else ""
            return True, f"dry_run_ok: fields filled, cv_attached={cv_attached}, submit_enabled={is_enabled}{extra}"

        await submit_btn.click()
        await page.wait_for_timeout(4000)

        body_lower = await page.evaluate("() => document.body ? document.body.innerText.toLowerCase() : ''")
        if any(m in body_lower for m in (
            "thank you",
            "application received",
            "successfully submitted",
            "we received your application",
            "merci pour votre candidature",
            "candidature envoyée",
            "candidature a bien été",
            "nous avons bien reçu",
        )):
            return True, "Confirmed applied on HiBob Careers"

        post_blocker = await detect_blocker(page)
        if post_blocker["kind"] != "form_actionable":
            return False, f"Post-submit blocked ({post_blocker['kind']}): {post_blocker['reason']}"

        val_errors = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll("[role='alert'], .error, [class*='error' i], [class*='invalid' i]"))
                .map(e => (e.innerText || '').trim().slice(0, 120))
                .filter(Boolean)
                .slice(0, 5);
        }""")
        err_detail = f" | errors={val_errors}" if val_errors else ""
        return False, f"Apply clicked but no confirmation message detected (cv_attached={cv_attached}{err_detail})"
