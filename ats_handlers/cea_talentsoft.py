"""
CEA (TalentSoft FastApply) candidate portal handler for www.emploi.cea.fr.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class CEATalentSoftHandler(BaseATSHandler):
    ats_name = "CEATalentSoft"
    domains = ["emploi.cea.fr", "www.emploi.cea.fr"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "emploi.cea.fr" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            await asyncio.sleep(2.5)

            for sel in ["button#onetrust-accept-btn-handler", "button:has-text('Accepter')", "button:has-text('Tout accepter')"]:
                try:
                    btn = page.locator(sel).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        await asyncio.sleep(1)
                        break
                except Exception:
                    pass

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ["vous avez déjà postulé", "déjà candidaté", "offre n'est plus disponible", "offre expirée"]):
                if "n'est plus disponible" in body_init or "expirée" in body_init:
                    return False, "CEA job expired"
                return True, "Already applied on CEA"

            if "/mon-compte/candidature/" not in page.url.lower():
                for sel in [
                    "a:has-text('Postuler')", "button:has-text('Postuler')",
                    "a:has-text('Je postule')", "button:has-text('Je postule')",
                    "input[value*='Postuler']"
                ]:
                    try:
                        b = page.locator(sel).first
                        if await b.count() > 0 and await b.is_visible():
                            await b.click()
                            await asyncio.sleep(3)
                            break
                    except Exception:
                        pass

            # Check if login form appeared (session expired)
            if await page.locator("input[type='password']:visible").count() > 0:
                return False, "CEA session expired (login required)"

            body_after = (await page.locator("body").inner_text()).lower()
            if any(k in body_after for k in ["vous avez déjà postulé", "déjà candidaté"]):
                return True, "Already applied on CEA"

            # Fill FastApply identity fields if empty
            field_map = [
                ("#ctl00_ctl00_corpsRoot_corps_fastApply_textboxName", self.candidate["last_name"]),
                ("#ctl00_ctl00_corpsRoot_corps_fastApply_textboxFirstName", self.candidate["first_name"]),
                ("#ctl00_ctl00_corpsRoot_corps_fastApply_textboxEmail", self.candidate["email"]),
            ]
            for sel, val in field_map:
                try:
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and await loc.is_visible():
                        cur = await loc.input_value()
                        if not cur or not cur.strip():
                            await loc.fill(val)
                except Exception:
                    pass

            # Attach CV if not already attached
            if self.cv_path.exists():
                try:
                    cv_inp = page.locator("input[id$='ctl00_MultiPJAndSelection_BlocPJ_UploadAttachedFileControl_PJ']").first
                    add_btn = page.locator("input[id$='ctl00_MultiPJAndSelection_BlocPJ_UploadAttachedFileControl_btnAddPJ']").first
                    if await cv_inp.count() > 0 and await cv_inp.is_visible():
                        body_txt = (await page.locator("body").inner_text()).lower()
                        if "javier_monterroso" not in body_txt:
                            await cv_inp.set_input_files(str(self.cv_path))
                            await asyncio.sleep(1)
                            if await add_btn.count() > 0 and await add_btn.is_visible():
                                await add_btn.click()
                                await asyncio.sleep(3.5)
                except Exception as e:
                    print(f"[{self.ats_name}] CV attach warn: {e}", flush=True)

            # Click Envoyer (not Envoyer et compléter)
            submit_btn = page.locator(
                "input[name='ctl00$ctl00$corpsRoot$corps$ctl05'][value='Envoyer'], "
                "input[type='submit'][value='Envoyer']"
            ).first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                await submit_btn.scroll_into_view_if_needed()
                await submit_btn.click()
                for _ in range(10):
                    await asyncio.sleep(1)
                    body = (await page.locator("body").inner_text()).lower()
                    if any(k in body for k in [
                        "merci", "candidature a bien été", "enregistrée",
                        "prise en compte", "accusé de réception", "déjà postulé"
                    ]):
                        return True, f"Confirmed CEA submission on {page.url}"

                # Log validation errors if any
                try:
                    errs = await page.locator(".error:visible, .validation-summary-errors:visible, [class*='Error']:visible, span[style*='Red']:visible").all_inner_texts()
                    errs = [e.strip() for e in errs if e.strip()]
                    if errs:
                        print(f"[{self.ats_name}] Validation errors: {errs[:5]}", flush=True)
                except Exception:
                    pass

            return False, f"CEA submission not confirmed (URL: {page.url})"
        except Exception as e:
            return False, str(e)
