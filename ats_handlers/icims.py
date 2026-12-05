"""
Handler for iCIMS ATS portals (*.icims.com) using iframe#icims_content_iframe.
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler
from ats_handlers.successfactors import _load_env_creds


class ICIMSHandler(BaseATSHandler):
    ats_name = "iCIMS"
    domains = ["icims.com", "recrutement.axa.fr", "careers.axa.com", "careers.danone.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return any(d in domain or d in u for d in self.domains)

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            if resp and resp.status == 404:
                return False, "iCIMS job closed (404)"
            await asyncio.sleep(4)

            for c_sel in (
                "button#onetrust-accept-btn-handler",
                "button:has-text('Tout accepter')",
                "button:has-text('Accepter')",
                "button:has-text('Accept All')",
                "button:has-text('Accept')",
            ):
                try:
                    cbtn = page.locator(c_sel).first
                    if await cbtn.count() > 0 and await cbtn.is_visible():
                        await cbtn.click()
                        await asyncio.sleep(0.8)
                        break
                except Exception:
                    pass

            # Follow wrapper link if on corporate portal (e.g. recrutement.axa.fr -> careers-fr-axa.icims.com)
            if "icims.com" not in page.url.lower():
                ext_link = page.locator("a[href*='icims.com']:visible, a:has-text('Postuler'):visible, a:has-text('Apply'):visible").first
                if await ext_link.count() > 0:
                    href = await ext_link.get_attribute("href")
                    if href and "icims.com" in href.lower():
                        await page.goto(href, wait_until="domcontentloaded", timeout=35000)
                        await asyncio.sleep(4)
                    else:
                        await ext_link.click()
                        await asyncio.sleep(4)

            fl = page.frame_locator("iframe#icims_content_iframe, iframe[name='icims_content_iframe']").first
            # Fallback to main page if iframe is not present
            target = fl if await page.locator("iframe#icims_content_iframe, iframe[name='icims_content_iframe']").count() > 0 else page

            # Step 1: Email + GDPR checkbox inside iframe
            email_inp = target.locator("input#email:visible, input[name='css_loginName']:visible").first
            if await email_inp.count() > 0:
                await email_inp.fill(self.candidate["email"])
                gdpr = target.locator("input#accept_gdpr").first
                if await gdpr.count() > 0 and not await gdpr.is_checked():
                    await gdpr.check()
                    await asyncio.sleep(0.5)
                sub = target.locator("input#enterEmailSubmitButton, input[type='submit']:visible").first
                if await sub.count() > 0:
                    if not await sub.is_enabled():
                        return False, f"iCIMS submit button disabled (manual/captcha required) on {page.url}"
                    await sub.click()
                    await asyncio.sleep(4)

            # Step 2: Check if password / login or CV upload / profile form
            pw_inp = target.locator("input[type='password']:visible").first
            if await pw_inp.count() > 0:
                _, pw = _load_env_creds()
                if pw:
                    await pw_inp.fill(pw)
                    login_btn = target.locator("input[type='submit']:visible, button[type='submit']:visible").first
                    if await login_btn.count() > 0:
                        await login_btn.click()
                        await asyncio.sleep(4)
                if await target.locator("input[type='password']:visible").count() > 0:
                    return False, f"iCIMS login/account creation required on {page.url}"

            # Step 3: Fill application form & upload CV if present
            if self.cv_path.exists():
                f_inp = target.locator("input[type='file']").first
                if await f_inp.count() > 0:
                    await f_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(3)

            submit_btn = target.locator("input[type='submit'][value*='Envoyer' i]:visible, input[type='submit'][value*='Submit' i]:visible, button:has-text('Submit'):visible").first
            if await submit_btn.count() > 0:
                await submit_btn.click()
                await asyncio.sleep(5)
                txt = (await target.locator("body").inner_text()).lower()
                if any(k in txt for k in ("thank you", "merci", "candidature a été", "application has been", "submitted")):
                    return True, f"Confirmed iCIMS submission ({page.url})"

            return False, f"iCIMS form requires manual review on {page.url}"
        except Exception as e:
            return False, str(e)
