"""
Handler for TzPortal ATS (*.tzportal.io — e.g. Bpifrance).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class TzPortalHandler(BaseATSHandler):
    ats_name = "TzPortal"
    domains = ["tzportal.io"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "tzportal.io" in domain.lower() or "tzportal.io" in url.lower()

    async def _select_choice_option(self, page: Page, select_id: str, preferred_texts) -> None:
        """Handles native <select> and Choices.js wrappers used by TzPortal."""
        try:
            sel = page.locator(f"select#{select_id}").first
            if await sel.count() == 0:
                return
            options = await sel.evaluate("""s => Array.from(s.options).map(o => ({v: o.value, t: (o.text||'').trim()}))""")
            target = None
            for pref in preferred_texts:
                p_low = pref.lower()
                for opt in options:
                    if opt["v"] and (opt["t"].lower() == p_low or p_low in opt["t"].lower()):
                        target = opt
                        break
                if target:
                    break
            if not target:
                return

            # Try setting native select + dispatching change
            await page.evaluate("""({id, val}) => {
                const s = document.getElementById(id);
                if (!s) return;
                s.value = val;
                s.dispatchEvent(new Event('change', {bubbles: true}));
                s.dispatchEvent(new Event('input', {bubbles: true}));
            }""", {"id": select_id, "val": target["v"]})

            # If wrapped in Choices.js, also click through UI so internal state updates
            wrapper = page.locator(f"select#{select_id}").locator("xpath=ancestor::div[contains(@class,'choices')][1]")
            if await wrapper.count() > 0:
                await wrapper.click()
                await asyncio.sleep(0.4)
                opt_el = wrapper.locator(f".choices__list--dropdown .choices__item:has-text('{target['t']}')").first
                if await opt_el.count() > 0:
                    await opt_el.click()
                    await asyncio.sleep(0.3)
        except Exception:
            pass

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "TzPortal job closed (404)"
            await asyncio.sleep(3)

            # Accept cookies if shown
            try:
                ck = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter'), button:has-text('Tout accepter')").first
                if await ck.count() > 0 and await ck.is_visible():
                    await ck.click()
                    await asyncio.sleep(0.5)
            except Exception:
                pass

            # Click Postuler if not yet on form
            if await page.locator("input#firstName, input#apply-cv-upload-input").count() == 0:
                btn = page.locator("a:has-text('Postuler'):visible, button:has-text('Postuler'):visible, a:has-text('POSTULER'):visible, button:has-text('POSTULER'):visible").first
                if await btn.count() > 0:
                    await btn.click()
                    await asyncio.sleep(2.5)

            # Upload CV first (some portals auto-parse and advance wizard after ~5-15s)
            if self.cv_path.exists():
                cv_inp = page.locator("input#apply-cv-upload-input, input[type='file']").first
                if await cv_inp.count() > 0:
                    await cv_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    try:
                        await page.locator("input#firstName, input[name='firstName'], input#email, input[name='email']").first.wait_for(state="visible", timeout=25000)
                    except Exception:
                        await asyncio.sleep(3)

            # Fill standard candidate fields
            await self._select_choice_option(page, "civility", ["M.", "Monsieur", "Mr"])
            field_map = [
                ("input#firstName, input[name='firstName']", self.candidate["first_name"]),
                ("input#lastName, input[name='lastName']", self.candidate["last_name"]),
                ("input#email, input[name='email']", self.candidate["email"]),
                ("input#phone, input[name='phone']", self.candidate["phone"]),
            ]
            for sel, val in field_map:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(val)

            if cover_letter_text:
                msg = page.locator("textarea#message, textarea[name='message']").first
                if await msg.count() > 0 and await msg.is_visible():
                    await msg.fill(cover_letter_text[:2500])

            await self._select_choice_option(page, "desiredContract", ["CDI"])
            await self._select_choice_option(page, "handicap", ["Non", "No"])
            await self._select_choice_option(page, "authorization", ["Non", "No"])

            # Consent checkbox (hidden input behind styled label)
            await page.evaluate("""() => {
                const cb = document.getElementById('consentement') || document.querySelector("input[name='consentement']");
                if (!cb) return;
                if (!cb.checked) {
                    const lbl = document.querySelector("label[for='consentement']");
                    if (lbl) lbl.click();
                    if (!cb.checked) {
                        cb.checked = true;
                        cb.dispatchEvent(new Event('input', {bubbles: true}));
                        cb.dispatchEvent(new Event('change', {bubbles: true}));
                    }
                }
            }""")

            await asyncio.sleep(1)
            submit_btn = page.locator("button:has-text('POSTULER'):visible, button:has-text('Postuler'):visible, button[type='submit']:visible").last
            if await submit_btn.count() == 0:
                return False, "TzPortal submit button not found"

            await submit_btn.scroll_into_view_if_needed()
            await submit_btn.click()

            confirm_markers = (
                "candidature envoyée",
                "votre candidature a bien été",
                "merci pour votre candidature",
                "nous avons bien reçu",
                "confirmation",
                "already applied",
                "déjà postulé",
            )
            for _ in range(8):
                await asyncio.sleep(1.5)
                txt = (await page.locator("body").inner_text()).lower()
                if any(m in txt for m in confirm_markers):
                    return True, f"Confirmed TzPortal submission ({page.url})"

                has_cap = await page.evaluate("""() => {
                    const ifs = Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i]"));
                    return ifs.some(f => {
                        const r = f.getBoundingClientRect();
                        return r.width > 80 && r.height > 60 && f.offsetParent !== null;
                    });
                }""")
                if has_cap:
                    return False, "TzPortal CAPTCHA challenge detected"

            return False, f"TzPortal submission unconfirmed ({page.url})"
        except Exception as e:
            return False, f"TzPortal error: {e}"
