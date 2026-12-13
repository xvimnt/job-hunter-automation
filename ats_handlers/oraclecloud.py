"""
Handler for Oracle Cloud HCM Recruiting (*.oraclecloud.com).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class OracleCloudHandler(BaseATSHandler):
    ats_name = "OracleCloud"
    domains = ["oraclecloud.com", "fa.em2.oraclecloud.com", "fa.ocs.oraclecloud.com", "talents.hermes.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return "oraclecloud.com" in domain or "oraclecloud.com" in u or "/sites/cx/" in u or "talents.hermes.com" in domain

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading URL: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            if resp and resp.status == 404:
                return False, "OracleCloud job closed (404)"
            await asyncio.sleep(4)

            body_low = (await page.locator("body").inner_text()).lower()
            if any(
                k in body_low
                for k in (
                    "n'est plus disponible",
                    "no longer available",
                    "no longer open",
                    "posting has expired",
                    "job is no longer",
                )
            ):
                return False, "OracleCloud job closed"

            # Cookie banner
            for c_sel in ("button:has-text('I AGREE'):visible", "button:has-text('ACCEPTER'):visible", "button:has-text('Accept'):visible"):
                try:
                    btn = page.locator(c_sel).first
                    if await btn.count() > 0:
                        await btn.click()
                        await asyncio.sleep(1)
                        break
                except Exception:
                    pass

            # Click APPLY NOW / POSTULER if on job description page (SPA may redirect /apply/email -> /job/<id>)
            for _ in range(3):
                apply_now = page.locator("button:has-text('APPLY NOW'):visible, button:has-text('POSTULER'):visible, a:has-text('APPLY NOW'):visible").first
                if await apply_now.count() > 0:
                    await apply_now.click()
                    await asyncio.sleep(4)
                    break
                if await page.locator("input#primary-email-0:visible").count() > 0:
                    break
                await asyncio.sleep(1.5)

            # Step 1: Email + Legal Disclaimer (/apply/email)
            email_inp = page.locator("input#primary-email-0:visible, input[name='primary-email']:visible").first
            if await email_inp.count() > 0:
                await email_inp.fill(self.candidate["email"])
                cb = page.locator("input#legal-disclaimer-checkbox").first
                if await cb.count() > 0 and not await cb.is_checked():
                    lbl = page.locator("label#legal-disclaimer-checkbox-label, label[for='legal-disclaimer-checkbox']").first
                    if await lbl.count() > 0:
                        await lbl.click()
                        await asyncio.sleep(1)
                        agree_tc = page.locator(
                            "#__oj_zorder_container button:has-text(\"J'ACCEPTE\"):visible, "
                            "#__oj_zorder_container button:has-text('ACCEPTER'):visible, "
                            "#__oj_zorder_container button:has-text('AGREE'):visible, "
                            "#__oj_zorder_container button.app-dialog__footer-button:visible, "
                            "button:text-is('AGREE'):visible"
                        ).first
                        if await agree_tc.count() > 0:
                            await agree_tc.click()
                            await asyncio.sleep(1.0)
                        if await page.locator("#__oj_zorder_container .app-dialog__footer-button:visible").count() > 0:
                            await page.locator("#__oj_zorder_container .app-dialog__footer-button:visible").first.click()
                            await asyncio.sleep(1.0)
                    if not await cb.is_checked():
                        try:
                            await cb.check(force=True)
                            await asyncio.sleep(0.5)
                        except Exception:
                            pass
                next_btn = page.locator("button[type='submit']:has-text('NEXT'):visible, button[type='submit']:has-text('SUIVANT'):visible, button:has-text('NEXT'):visible, button:has-text('SUIVANT'):visible").first
                if await next_btn.count() > 0:
                    await next_btn.click()
                    await asyncio.sleep(5)

            body_after = (await page.locator("body").inner_text()).lower()
            if any(k in body_after for k in ("verification code", "one-time", "code de vérification", "code vérification", "confirmer votre identité", "passcode", "verify your email")):
                return False, f"OracleCloud email verification code required on {page.url}"

            # Step 2+: Multi-step application form (CV upload + fields + NEXT/SUBMIT)
            for _step in range(5):
                if self.cv_path.exists():
                    f_inp = page.locator("input[type='file']").first
                    if await f_inp.count() > 0:
                        await f_inp.set_input_files(str(self.cv_path))
                        print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                        await asyncio.sleep(3)

                # Fill visible empty text/email/tel inputs
                inps = page.locator("input[type='text']:visible, input[type='tel']:visible, textarea:visible")
                for i in range(await inps.count()):
                    el = inps.nth(i)
                    if (await el.input_value()).strip():
                        continue
                    el_id = (await el.get_attribute("id") or "").lower()
                    el_name = (await el.get_attribute("name") or "").lower()
                    if "honey" in el_id or "honey" in el_name:
                        continue
                    lbl = await el.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : e.getAttribute('aria-label') || '').toLowerCase()")
                    if "first" in lbl or "prénom" in lbl:
                        await el.fill(self.candidate["first_name"])
                    elif "last" in lbl or "nom" in lbl:
                        await el.fill(self.candidate["last_name"])
                    elif "phone" in lbl or "téléphone" in lbl:
                        await el.fill(self.candidate["phone_local"])
                    elif "city" in lbl or "ville" in lbl:
                        await el.fill(self.candidate["city"])
                    elif "postal" in lbl or "zip" in lbl:
                        await el.fill(self.candidate["postal_code"])
                    elif "address" in lbl or "adresse" in lbl:
                        await el.fill(self.candidate["address"])

                sub_btn = page.locator("button:has-text('SUBMIT'):visible, button:has-text('ENVOYER'):visible, button:has-text('SOUMETTRE'):visible").first
                if await sub_btn.count() > 0:
                    await sub_btn.click()
                    await asyncio.sleep(5)
                    txt = (await page.locator("body").inner_text()).lower()
                    if any(k in txt for k in ("thank you for applying", "application has been submitted", "merci pour votre candidature", "candidature a été envoyée")):
                        return True, f"Confirmed OracleCloud submission ({page.url})"
                    break

                nxt = page.locator("button[type='submit']:has-text('NEXT'):visible, button[type='submit']:has-text('SUIVANT'):visible, button:has-text('NEXT'):visible, button:has-text('SUIVANT'):visible").first
                if await nxt.count() > 0:
                    await nxt.click()
                    await asyncio.sleep(4)
                else:
                    break

            return False, f"OracleCloud form requires manual review on {page.url}"
        except Exception as e:
            return False, str(e)
