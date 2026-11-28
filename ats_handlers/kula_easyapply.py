"""
Handler for easyapply.jobs (VONQ redirector), careers.kula.ai, and ats.welcometothejungle.com.
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class KulaEasyApplyHandler(BaseATSHandler):
    ats_name = "KulaEasyApply"
    domains = ["easyapply.jobs", "careers.kula.ai", "ats.welcometothejungle.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return any(d in domain or d in u for d in self.domains)

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading URL: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "EasyApply job closed (404)"
            await asyncio.sleep(3.5)

            cur = page.url.lower()
            body_low = (await page.locator("body").inner_text()).lower()
            if any(k in body_low for k in ("no longer available", "cette offre n'est plus", "offre expirée", "position has been closed", "job not found")):
                return False, "EasyApply job closed"

            # Case 1: Redirected to Welcome to the Jungle (www.welcometothejungle.com or ats.welcometothejungle.com)
            if "welcometothejungle.com" in cur:
                from wttj_form_autofill import fill_wttj_form
                # Check if already applied before opening modal
                if any(k in body_low for k in ("déjà postulé", "candidature envoyée", "envoyée le")):
                    return True, f"Confirmed WTTJ already applied ({page.url})"
                # Click Postuler if modal isn't open yet
                if await page.locator("[data-testid='apply-form-submit']").count() == 0:
                    postuler = page.locator("button:has-text('Postuler'):visible, a:has-text('Postuler'):visible, [data-testid='job_header-button-apply']:visible").first
                    if await postuler.count() > 0:
                        await postuler.click()
                        await asyncio.sleep(3)
                await fill_wttj_form(page, cover_letter_text or "")
                await asyncio.sleep(3.5)
                txt = (await page.locator("body").inner_text()).lower()
                if any(k in txt for k in ("envoyée", "candidature a bien été", "déjà postulé", "vous avez postulé")):
                    return True, f"Confirmed WTTJ via EasyApply ({page.url})"
                sub = page.locator("[data-testid='apply-form-submit']:visible").first
                if await sub.count() > 0:
                    await sub.click()
                    await asyncio.sleep(4)
                    txt = (await page.locator("body").inner_text()).lower()
                    if any(k in txt for k in ("envoyée", "candidature a bien été", "déjà postulé", "vous avez postulé")):
                        return True, f"Confirmed WTTJ via EasyApply ({page.url})"
                return False, f"WTTJ via EasyApply requires review ({page.url})"

            # Case 2: Redirected to Kula (careers.kula.ai)
            if "kula.ai" in cur:
                if self.cv_path.exists():
                    res = page.locator("input#resume, input[type='file']").first
                    if await res.count() > 0:
                        await res.set_input_files(str(self.cv_path))
                        print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                        await asyncio.sleep(2.5)

                field_map = [
                    ("input[id='info.first_name']:visible", self.candidate["first_name"]),
                    ("input[id='info.last_name']:visible", self.candidate["last_name"]),
                    ("input[id='info.email']:visible", self.candidate["email"]),
                    ("input#phone:visible", self.candidate["phone_local"]),
                    ("input[id='info.linkedin_url']:visible", self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt")),
                ]
                for sel, val in field_map:
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and not (await loc.input_value()).strip():
                        await loc.fill(val)

                # Address autocomplete
                addr = page.locator("input[id='info.address']:visible").first
                if await addr.count() > 0 and not (await addr.input_value()).strip():
                    await addr.fill("Paris, France")
                    await asyncio.sleep(1)
                    opt = page.locator("[role='option']:visible, li:has-text('Paris'):visible").first
                    if await opt.count() > 0:
                        await opt.click()

                # Additional text inputs
                add_inps = page.locator("input[id^='additional_info']:visible, textarea:visible")
                for i in range(await add_inps.count()):
                    el = add_inps.nth(i)
                    if (await el.input_value()).strip():
                        continue
                    ph = (await el.get_attribute("placeholder") or "").lower()
                    if "start" in ph or "date" in ph:
                        await el.fill("January 2027 (6 months)")
                    else:
                        await el.fill("Ingénieur IA & Logiciel (ECE Paris), disponible immédiatement pour un stage de 6 mois.")

                # Radio groups (Y/N)
                await page.evaluate("""() => {
                    const radios = Array.from(document.querySelectorAll("input[type='radio']"));
                    const names = new Set(radios.map(r => r.name).filter(Boolean));
                    for (const n of names) {
                        const grp = radios.filter(r => r.name === n);
                        if (grp.some(r => r.checked) || !grp.length) continue;
                        const box = grp[0].closest('div, fieldset');
                        const qTxt = (box ? box.innerText : '').toLowerCase();
                        const wantNo = ['sponsor', 'visa', 'rqth', 'disability'].some(k => qTxt.includes(k));
                        const pick = grp.find(r => {
                            const v = (r.value || '').toUpperCase();
                            return wantNo ? (v === 'N' || v === 'NO') : (v === 'Y' || v === 'YES');
                        }) || grp[0];
                        pick.click();
                    }
                }""")

                sub = page.locator("button[type='submit']:visible, button:has-text('Submit'):visible, button:has-text('Apply'):visible").first
                if await sub.count() > 0:
                    await sub.click()
                    await asyncio.sleep(5)
                    txt = (await page.locator("body").inner_text()).lower()
                    if any(k in txt for k in ("thank you", "application submitted", "merci", "candidature")):
                        return True, f"Confirmed Kula submission ({page.url})"

                return False, f"Kula form requires manual review on {page.url}"

            return False, f"EasyApply redirected to {page.url}"
        except Exception as e:
            return False, str(e)
