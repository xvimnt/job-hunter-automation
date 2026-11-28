"""
Generic TalentSoft ATS Handler (*.talent-soft.com, jobs.groupe-psa.com, detailoffre.aspx).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler
from ats_handlers.successfactors import _load_env_creds


class TalentSoftHandler(BaseATSHandler):
    ats_name = "TalentSoft"
    domains = ["talent-soft.com", "jobs.groupe-psa.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return any(d in domain or d in u for d in self.domains) or "detailoffre.aspx" in u

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "TalentSoft job closed (404)"
            await asyncio.sleep(2.5)

            for sel in ("button#onetrust-accept-btn-handler", "button:has-text('Tout accepter')", "button:has-text('Accepter')"):
                try:
                    btn = page.locator(sel).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        await asyncio.sleep(0.8)
                        break
                except Exception:
                    pass

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ("offre n'est plus disponible", "offre expirée", "n'est plus publiée", "no longer available")):
                return False, "TalentSoft job closed"
            if any(k in body_init for k in ("vous avez déjà postulé", "déjà candidaté")):
                return True, f"Already applied on TalentSoft ({page.url})"

            # Click Postuler button
            postuler = page.locator(
                "#ctl00_ctl00_corpsRoot_corps_bt_Postuler_Haut, "
                "input[id*='bt_Postuler']:visible, "
                "a:has-text('Postuler'):visible, "
                "button:has-text('Postuler'):visible"
            ).first
            if await postuler.count() > 0:
                await postuler.click()
                await asyncio.sleep(3.5)

            # Handle login wall if present
            if await page.locator("input#Login:visible").count() > 0 and await page.locator("input#Password:visible").count() > 0:
                email, pw = _load_env_creds()
                email = email or self.candidate["email"]
                if pw:
                    await page.locator("input#Login:visible").first.fill(email)
                    await page.locator("input#Password:visible").first.fill(pw)
                    await page.locator("input#btnConnexion:visible, button:has-text('Se connecter'):visible").first.click()
                    await asyncio.sleep(3.5)

                if await page.locator("input#Password:visible").count() > 0:
                    return False, f"TalentSoft login/account required on {page.url}"

            # Fill FastApply fields if visible
            field_map = [
                ("input[id$='fastApply_textboxName']:visible", self.candidate["last_name"]),
                ("input[id$='fastApply_textboxFirstName']:visible", self.candidate["first_name"]),
                ("input[id$='fastApply_textboxEmail']:visible", self.candidate["email"]),
            ]
            for sel, val in field_map:
                loc = page.locator(sel).first
                if await loc.count() > 0 and not (await loc.input_value()).strip():
                    await loc.fill(val)

            # Attach CV if file input exists
            if self.cv_path.exists():
                cv_inp = page.locator("input[id$='UploadAttachedFileControl_PJ'], input[type='file']").first
                if await cv_inp.count() > 0:
                    await cv_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(1.5)
                    add_btn = page.locator("input[id$='UploadAttachedFileControl_btnAddPJ']:visible").first
                    if await add_btn.count() > 0:
                        await add_btn.click()
                        await asyncio.sleep(3)

            # Submit if Envoyer button visible
            sub = page.locator("input[type='submit'][value='Envoyer']:visible, button:has-text('Envoyer'):visible").first
            if await sub.count() > 0:
                await sub.click()
                await asyncio.sleep(4)
                txt = (await page.locator("body").inner_text()).lower()
                if any(k in txt for k in ("merci", "candidature a bien été", "enregistrée", "prise en compte", "accusé de réception", "déjà postulé")):
                    return True, f"Confirmed TalentSoft submission ({page.url})"

            return False, f"TalentSoft form requires manual review on {page.url}"
        except Exception as e:
            return False, str(e)
