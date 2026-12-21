"""
Handler for Matador Jobs WordPress ATS forms (e.g. kaino-consulting.com).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class MatadorWPHandler(BaseATSHandler):
    ats_name = "MatadorWP"
    domains = ["kaino-consulting.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "kaino-consulting.com" in domain.lower() or "matador-submit" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "MatadorWP job closed (404)"
            await asyncio.sleep(2.5)

            # Accept cookies if shown
            try:
                ck = page.locator("button:has-text('Accepter'), button:has-text('Tout accepter'), a:has-text('Accepter')").first
                if await ck.count() > 0 and await ck.is_visible():
                    await ck.click()
                    await asyncio.sleep(0.5)
            except Exception:
                pass

            # Click Postuler anchor if form not visible
            if await page.locator("input#firstName:visible, input#matador-submit").count() == 0:
                btn = page.locator("a[href='#application']:visible, a:has-text('Postuler'):visible, button:has-text('Postuler'):visible").first
                if await btn.count() > 0:
                    await btn.click()
                    await asyncio.sleep(1.5)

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

            if self.cv_path.exists():
                f_inp = page.locator("input#resume, input[name='resume'], input[type='file']").first
                if await f_inp.count() > 0:
                    await f_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(1.5)

            # Check required privacy/TOS boxes; NEVER fill honeypot input#job-seeker!
            for cb_sel in ("input#privacy_policy_opt_in-1", "input#terms_of_service_opt_in-1"):
                cb = page.locator(cb_sel).first
                if await cb.count() > 0 and not await cb.is_checked():
                    await cb.check(force=True)

            submit_btn = page.locator("input#matador-submit, input[type='submit']:visible, button[type='submit']:visible").first
            if await submit_btn.count() == 0:
                return False, "MatadorWP submit button not found"

            await submit_btn.scroll_into_view_if_needed()
            await submit_btn.click()

            confirm_markers = (
                "candidature envoyée",
                "votre candidature a bien été",
                "merci pour votre candidature",
                "nous avons bien reçu",
                "thank you for applying",
                "application submitted",
                "application received",
            )
            for _ in range(8):
                await asyncio.sleep(1.5)
                txt = (await page.locator("body").inner_text()).lower()
                u_low = page.url.lower()
                if any(m in txt for m in confirm_markers) or "matador-apply=complete" in u_low or "thank-you-for-your-application" in u_low:
                    return True, f"Confirmed MatadorWP submission ({page.url})"

                has_cap = await page.evaluate("""() => {
                    const ifs = Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i]"));
                    return ifs.some(f => {
                        const r = f.getBoundingClientRect();
                        return r.width > 80 && r.height > 60 && f.offsetParent !== null;
                    });
                }""")
                if has_cap:
                    return False, "MatadorWP CAPTCHA challenge detected"

            return False, f"MatadorWP submission unconfirmed ({page.url})"
        except Exception as e:
            return False, f"MatadorWP error: {e}"
