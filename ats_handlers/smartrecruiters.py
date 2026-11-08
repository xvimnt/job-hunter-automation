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
            apply_btn = page.locator("a:has-text('Je suis intéressé'), a:has-text('I\\'m interested'), a[href*='oneclick-ui']").first
            if await apply_btn.count() == 0:
                return False, "Apply button not found on SmartRecruiters landing page"

            target_url = await apply_btn.get_attribute("href")
            await apply_btn.click()
            await asyncio.sleep(5)

            # Check if DataDome / Geocaptcha intercepted
            content = await page.content()
            if "geo.captcha-delivery.com" in content or "datadome" in content.lower():
                print(f"[{self.ats_name}] DataDome captcha detected on oneclick-ui form.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

            # Check if form loaded
            if await page.locator("input[name*='first_name'], input[id*='first-name']").count() > 0:
                await page.locator("input[name*='first_name'], input[id*='first-name']").first.fill(self.candidate["first_name"])
                await page.locator("input[name*='last_name'], input[id*='last-name']").first.fill(self.candidate["last_name"])
                await page.locator("input[name*='email'], input[type='email']").first.fill(self.candidate["email"])
                await page.locator("input[name*='phone'], input[type='tel']").first.fill(self.candidate["phone"])

                if self.cv_path.exists():
                    await page.locator("input[type='file']").first.set_input_files(str(self.cv_path))

                if cover_letter_text:
                    cl_box = page.locator("textarea").first
                    if await cl_box.count() > 0:
                        await cl_box.fill(cover_letter_text)

                submit_btn = page.locator("button[type='submit']:has-text('Envoyer'), button:has-text('Submit')").first
                if await submit_btn.count() > 0:
                    await submit_btn.click()
                    await asyncio.sleep(8)
                    body = (await page.inner_text("body")).lower()
                    if "merci" in body or "thank you" in body:
                        return True, "Application Submitted & Confirmed on SmartRecruiters"

            return False, f"SmartRecruiters form could not be submitted automatically (Anti-bot: {target_url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
