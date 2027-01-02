"""
Handler for jobposting.pro external application forms.
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class JobpostingProHandler(BaseATSHandler):
    ats_name = "JobpostingPro"
    domains = ["jobposting.pro"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "jobposting.pro" in domain.lower() or "jobposting.pro" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        if "#postuler" not in url:
            url = url.rstrip("/") + "#postuler"
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "JobpostingPro job closed (404)"
            await asyncio.sleep(2.5)

            # Click Postuler anchor if form not visible
            if await page.locator("input[name='prenom']:visible").count() == 0:
                btn = page.locator("a[href='#postuler']:visible, a:has-text('Postuler'):visible, button:has-text('Postuler'):visible").first
                if await btn.count() > 0:
                    await btn.click()
                    await asyncio.sleep(1.5)

            field_map = [
                ("input[name='prenom']", self.candidate["first_name"]),
                ("input[name='nom']", self.candidate["last_name"]),
                ("input[name='email']", self.candidate["email"]),
                ("input[name='tel']", self.candidate.get("phone_local") or self.candidate["phone"]),
            ]
            for sel, val in field_map:
                loc = page.locator(sel).first
                if await loc.count() > 0:
                    await loc.fill(val)

            # Upload CV (note: 2MB limit on jobposting.pro; Javier_Monterroso_CV_2027.pdf is ~496KB)
            if self.cv_path.exists():
                f_inp = page.locator("input[name='cv'], input[type='file']").first
                if await f_inp.count() > 0:
                    await f_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(1.2)

            motiv = page.locator("textarea[name='motiv']").first
            if await motiv.count() > 0 and cover_letter_text:
                # Some forms collapse the textarea behind a toggle link
                if not await motiv.is_visible():
                    tog = page.locator("a:has-text('personnaliser'), button:has-text('personnaliser'), *:has-text('cliquez ici')").first
                    if await tog.count() > 0:
                        try:
                            await tog.click()
                            await asyncio.sleep(0.5)
                        except Exception:
                            pass
                if await motiv.is_visible():
                    await motiv.fill(cover_letter_text[:2000])

            submit_btn = page.locator("input[name='envoi'][type='submit'], input[type='submit']:visible, button[type='submit']:visible").first
            if await submit_btn.count() == 0:
                return False, "JobpostingPro submit button not found"

            await submit_btn.scroll_into_view_if_needed()
            await submit_btn.click()

            confirm_markers = (
                "candidature envoyée",
                "candidature bien reçue",
                "candidature bien réceptionnée",
                "déjà bien réceptionné",
                "votre candidature a bien été",
                "merci pour votre candidature",
                "nous avons bien reçu",
                "bien été transmise",
                "bien été enregistrée",
            )
            for _ in range(8):
                await asyncio.sleep(1.5)
                txt = (await page.locator("body").inner_text()).lower()
                if any(m in txt for m in confirm_markers):
                    return True, f"Confirmed JobpostingPro submission ({page.url})"

                has_cap = await page.evaluate("""() => {
                    const ifs = Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i]"));
                    return ifs.some(f => {
                        const r = f.getBoundingClientRect();
                        return r.width > 80 && r.height > 60 && f.offsetParent !== null;
                    });
                }""")
                if has_cap:
                    return False, "JobpostingPro CAPTCHA challenge detected"

            return False, f"JobpostingPro submission unconfirmed ({page.url})"
        except Exception as e:
            return False, f"JobpostingPro error: {e}"
