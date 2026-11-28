"""
Handler for TalentPlug ATS portals (api.mytalentplug.com, application.mytalentplug.com).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class TalentPlugHandler(BaseATSHandler):
    ats_name = "TalentPlug"
    domains = ["mytalentplug.com", "api.mytalentplug.com", "application.mytalentplug.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "mytalentplug.com" in domain or "mytalentplug.com" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "TalentPlug job closed (404)"
            await asyncio.sleep(4)

            body_low = (await page.locator("body").inner_text()).lower()
            if any(k in body_low for k in ("offre expirée", "n'est plus disponible", "offre pourvue", "no longer available", "position has been filled")):
                return False, "TalentPlug job closed"

            # Click Postuler if on wrapper company page (e.g. fr.elis.com)
            postuler = page.locator("a:has-text('Postuler'):visible, button:has-text('Postuler'):visible").first
            if await postuler.count() > 0:
                await postuler.click()
                await asyncio.sleep(3.5)

            # Upload CV if file input exists
            if self.cv_path.exists():
                f_inp = page.locator("input[type='file']").first
                if await f_inp.count() > 0:
                    await f_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(2.5)

            # Fill standard candidate fields
            inps = page.locator("input[type='text']:visible, input[type='email']:visible, input[type='tel']:visible, textarea:visible")
            for i in range(await inps.count()):
                el = inps.nth(i)
                if (await el.input_value()).strip():
                    continue
                meta = await el.evaluate("e => ((e.name||'') + ' ' + (e.id||'') + ' ' + (e.placeholder||'') + ' ' + (e.labels && e.labels[0] ? e.labels[0].innerText : '')).toLowerCase()")
                if "first" in meta or "prénom" in meta:
                    await el.fill(self.candidate["first_name"])
                elif "last" in meta or "nom" in meta:
                    await el.fill(self.candidate["last_name"])
                elif "email" in meta or "mail" in meta:
                    await el.fill(self.candidate["email"])
                elif "phone" in meta or "tél" in meta or "mobile" in meta:
                    await el.fill(self.candidate["phone_local"])

            # Check consent checkboxes
            cbs = page.locator("input[type='checkbox']:visible")
            for i in range(await cbs.count()):
                cb = cbs.nth(i)
                if not await cb.is_checked():
                    await cb.check()

            sub = page.locator("button[type='submit']:visible, button:has-text('Envoyer'):visible, button:has-text('Postuler'):visible").first
            if await sub.count() > 0:
                await sub.click()
                await asyncio.sleep(5)
                txt = (await page.locator("body").inner_text()).lower()
                if any(k in txt for k in ("merci", "candidature a bien été", "candidature envoyée", "thank you", "submitted")):
                    return True, f"Confirmed TalentPlug submission ({page.url})"

            return False, f"TalentPlug form requires manual review on {page.url}"
        except Exception as e:
            return False, str(e)
