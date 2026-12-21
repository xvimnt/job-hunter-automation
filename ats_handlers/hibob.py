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
            app_tab = page.locator("text=Application").first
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
                add_file_btn = page.locator("button:has-text('Add file')").first
                if await add_file_btn.count() > 0:
                    try:
                        async with page.expect_file_chooser(timeout=5000) as fc_info:
                            await add_file_btn.click()
                        fc = await fc_info.value
                        await fc.set_files(str(self.cv_path))
                        cv_attached = True
                        await page.wait_for_timeout(1000)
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

        submit_btn = page.locator("button:has-text('Apply')").last
        if await submit_btn.count() == 0:
            return False, "Apply submit button not found on HiBob form"

        if dry_run:
            is_enabled = await submit_btn.is_enabled()
            return True, f"dry_run_ok: fields filled, cv_attached={cv_attached}, submit_enabled={is_enabled}"

        await submit_btn.click()
        await page.wait_for_timeout(4000)

        body_lower = await page.evaluate("() => document.body ? document.body.innerText.toLowerCase() : ''")
        if any(m in body_lower for m in ("thank you", "application received", "successfully submitted", "we received your application")):
            return True, "Confirmed applied on HiBob Careers"

        post_blocker = await detect_blocker(page)
        if post_blocker["kind"] != "form_actionable":
            return False, f"Post-submit blocked ({post_blocker['kind']}): {post_blocker['reason']}"

        return False, "Apply clicked but no confirmation message detected"
