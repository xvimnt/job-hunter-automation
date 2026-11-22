"""
SmartRecruiters candidate portal handler.
Detects DataDome / Cloudflare Captcha on oneclick-ui.
If blocked by captcha, marks as 'captcha_detected' with 1-click apply URL recorded
so user or persistent session can complete it cleanly without false positive.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class SmartRecruitersHandler(BaseATSHandler):
    ats_name = "SmartRecruiters"
    domains = ["jobs.smartrecruiters.com", "smartrecruiters.com", "smartr.me"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "smartrecruiters" in url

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

            # Find apply link
            apply_btn = page.locator(
                "a#st-apply, a[href*='oneclick-ui'], "
                "a:has-text('Je suis intéressé'), button:has-text('Je suis intéressé'), "
                "a:has-text(\"I'm interested\"), button:has-text(\"I'm interested\")"
            ).first
            if await apply_btn.count() == 0:
                return False, "Apply button not found on SmartRecruiters landing page"

            target_url = await apply_btn.get_attribute("href")
            await apply_btn.click()
            await asyncio.sleep(5)

            # Check if an actual DataDome / CAPTCHA challenge intercepted (do not false-positive on telemetry scripts)
            content = await page.content()
            has_captcha_iframe = await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0
            if "geo.captcha-delivery.com" in page.url or "geo.captcha-delivery.com" in content or has_captcha_iframe:
                print(f"[{self.ats_name}] DataDome captcha challenge detected on oneclick-ui form.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

            # SmartRecruiters oneclick-ui renders fields inside Shadow DOM web components (spl-input, spl-dropzone)
            for step in range(3):
                # Upload CV to spl-dropzone (skipping profile photo file input)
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
                        await asyncio.sleep(2.5)

                field_map = [
                    ("#first-name-input input, input[name*='first_name'], input[id*='first-name']", self.candidate["first_name"]),
                    ("#last-name-input input, input[name*='last_name'], input[id*='last-name']", self.candidate["last_name"]),
                    ("#email-input input, input[name='email'], input[type='email']", self.candidate["email"]),
                    ("#confirm-email-input input", self.candidate["email"]),
                    ("#phone-number-input input, spl-phone-field input, input[type='tel']", self.candidate["phone"]),
                    ("#location-input input, spl-autocomplete input", f"{self.candidate['city']}, {self.candidate['country']}"),
                ]
                for sel, val in field_map:
                    try:
                        loc = page.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            cur = await loc.input_value()
                            if not cur or not cur.strip():
                                await loc.fill(val)
                                if "location" in sel or "autocomplete" in sel:
                                    await asyncio.sleep(1)
                                    opt = page.locator("[role='option']:visible, spl-menu-item:visible").first
                                    if await opt.count() > 0:
                                        await opt.click()
                    except Exception:
                        pass

                if cover_letter_text:
                    try:
                        cl_box = page.locator("textarea:visible").first
                        if await cl_box.count() > 0 and not (await cl_box.input_value()).strip():
                            await cl_box.fill(cover_letter_text)
                    except Exception:
                        pass

                await asyncio.sleep(1)

                # Re-check for CAPTCHA challenge before clicking Next / Submit
                if await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0 or "geo.captcha-delivery.com" in page.url:
                    return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

                submit_btn = page.locator(
                    "spl-button:has-text('Envoyer'):visible, button:has-text('Envoyer'):visible, "
                    "spl-button:has-text('Submit'):visible, button[type='submit']:has-text('Submit'):visible"
                ).first
                if await submit_btn.count() > 0:
                    await submit_btn.scroll_into_view_if_needed()
                    await submit_btn.click()
                    await asyncio.sleep(6)
                    body = (await page.inner_text("body")).lower()
                    if any(k in body for k in ["merci", "thank you", "candidature a bien été", "application submitted", "successfully submitted"]):
                        return True, "Application Submitted & Confirmed on SmartRecruiters"
                    break

                next_btn = page.locator(
                    "spl-button:has-text('Suivant'):visible, button:has-text('Suivant'):visible, "
                    "spl-button:has-text('Next'):visible, button:has-text('Next'):visible"
                ).first
                if await next_btn.count() > 0:
                    await next_btn.scroll_into_view_if_needed()
                    await next_btn.click()
                    await asyncio.sleep(3)
                    continue
                break

            return False, f"SmartRecruiters form could not be submitted automatically (URL: {page.url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
