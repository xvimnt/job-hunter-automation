"""
Handler for Nicoka ATS (*.nicoka.com — e.g. Teamis, Externatic).
"""

import asyncio
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


class NicokaHandler(BaseATSHandler):
    ats_name = "Nicoka"
    domains = ["nicoka.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "nicoka.com" in domain.lower() or "nicoka.com" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        if "/apply" not in url and "/public/jobs/" in url:
            base, *qs = url.split("?", 1)
            url = base.rstrip("/") + "/apply/" + ("?" + qs[0] if qs else "")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            if resp and resp.status == 404:
                return False, "Nicoka job closed (404)"
            await asyncio.sleep(2.5)

            # Accept cookie banner if present
            try:
                ck = page.locator("button:has-text('Accepter'), button:has-text('Tout accepter'), button#onetrust-accept-btn-handler").first
                if await ck.count() > 0 and await ck.is_visible():
                    await ck.click()
                    await asyncio.sleep(0.6)
            except Exception:
                pass

            body_low = (await page.locator("body").inner_text()).lower()
            if any(m in body_low for m in ("offre n'est plus disponible", "poste pourvu", "no longer available", "page introuvable")):
                return False, "Nicoka job closed"

            # If on job detail view without form, click Postuler to open form
            if await page.locator("input#first_name, input[name='first_name']").count() == 0:
                apply_link = page.locator("a[href*='/apply']:visible, button:has-text('Postuler'):visible, a:has-text('Postuler'):visible").first
                if await apply_link.count() > 0:
                    await apply_link.click()
                    await asyncio.sleep(2.5)

            # Fill candidate fields
            field_map = [
                ("input#first_name, input[name='first_name']", self.candidate["first_name"]),
                ("input#last_name, input[name='last_name']", self.candidate["last_name"]),
                ("input#email, input[name='email']", self.candidate["email"]),
            ]
            for sel, val in field_map:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(val)

            # Country dial code + phone
            try:
                region = page.locator("select#phone1_region, select[name='phone1_region']").first
                if await region.count() > 0 and await region.is_visible():
                    opts = await region.locator("option").all_inner_texts()
                    for idx, txt in enumerate(opts):
                        if "france" in txt.lower() or "+33" in txt:
                            await region.select_option(index=idx)
                            break
            except Exception:
                pass

            phone_loc = page.locator("input#phone1, input[name='phone1']").first
            if await phone_loc.count() > 0 and await phone_loc.is_visible():
                await phone_loc.fill(self.candidate.get("phone_local") or self.candidate["phone"])

            # Upload CV
            if self.cv_path.exists():
                f_inp = page.locator("input#file, input[name='file'], input[type='file']").first
                if await f_inp.count() > 0:
                    await f_inp.set_input_files(str(self.cv_path))
                    print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                    await asyncio.sleep(1.5)

            # Privacy consent checkbox
            consent = page.locator("input#privacyPolicyConsent, input[name='privacyPolicyConsent']").first
            if await consent.count() > 0 and not await consent.is_checked():
                await consent.check(force=True)

            # Optional cover letter textarea if present
            ta = page.locator("textarea:visible").first
            if await ta.count() > 0 and not (await ta.input_value()).strip() and cover_letter_text:
                await ta.fill(cover_letter_text[:2000])

            # Submit
            submit_btn = page.locator("button#apply, button[type='submit']:has-text('Postuler'), button[type='submit']").first
            if await submit_btn.count() == 0:
                return False, "Nicoka submit button not found"

            await submit_btn.scroll_into_view_if_needed()
            await submit_btn.click()

            confirm_markers = (
                "candidature envoyée",
                "votre candidature a bien été",
                "merci pour votre candidature",
                "nous avons bien reçu",
                "thank you for applying",
                "application received",
                "already applied",
                "déjà postulé",
            )
            for _ in range(8):
                await asyncio.sleep(1.5)
                txt = (await page.locator("body").inner_text()).lower()
                if any(m in txt for m in confirm_markers) or "success" in page.url.lower() or "confirm" in page.url.lower():
                    return True, f"Confirmed Nicoka submission ({page.url})"

                # Check visible captcha challenge without bypassing
                has_cap = await page.evaluate("""() => {
                    const ifs = Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='challenges.cloudflare.com' i]"));
                    return ifs.some(f => {
                        const r = f.getBoundingClientRect();
                        return r.width > 80 && r.height > 60 && f.offsetParent !== null;
                    });
                }""")
                if has_cap:
                    return False, "Nicoka CAPTCHA challenge detected"

            return False, f"Nicoka submission unconfirmed ({page.url})"
        except Exception as e:
            return False, f"Nicoka error: {e}"
