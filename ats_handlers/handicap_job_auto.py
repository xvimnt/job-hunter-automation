"""
Specialized ATS Handler for www.handicap-job.com.
Handles authentication via persisted portal credentials, checks external partner
redirects (/r/... -> talents-handicap.com), submits applications directly on
/account/postuler/oid/<oid>, and verifies submission in Mes Candidatures.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page

from ats_handlers.base_handler import BaseATSHandler


class HandicapJobHandler(BaseATSHandler):
    ats_name = "HandicapJob"
    domains = ["handicap-job.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "handicap-job.com" in (domain or "").lower() or "handicap-job.com" in (url or "").lower()

    async def ensure_logged_in(self, page: Page) -> bool:
        try:
            if "handicap-job.com" not in (page.url or "").lower():
                await page.goto("https://www.handicap-job.com/account/index", wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(1.5)

            if await page.locator('a[href*="/auth/logout"]').count() > 0:
                return True

            creds = self.candidate.get("portal_credentials", {}).get("handicap-job.com", {})
            login_url = creds.get("login_url", "https://www.handicap-job.com/auth/login")
            email = creds.get("email", self.candidate.get("email", "jvmonteros98@gmail.com"))
            password = creds.get("password", "")

            await page.goto(login_url, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.5)

            if await page.locator('a[href*="/auth/logout"]').count() > 0 or "/account" in (page.url or "").lower():
                return True

            login_input = page.locator("input#login:visible").first
            pwd_input = page.locator("input#password:visible").first
            if await login_input.count() > 0 and password:
                await login_input.fill(email)
                await pwd_input.fill(password)
                submit_btn = page.locator('input[type="submit"][value="Connexion"]:visible, button[type="submit"]:visible').first
                await submit_btn.click()
                await asyncio.sleep(2.5)

            return await page.locator('a[href*="/auth/logout"]').count() > 0 or "/account" in (page.url or "").lower()
        except Exception as e:
            print(f"  ⚠️ [HandicapJob] Error durante login: {e}", flush=True)
            return False

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        logged_in = await self.ensure_logged_in(page)
        if not logged_in:
            return False, "Failed to authenticate on handicap-job.com"

        target_url = job.get("apply_url") or job.get("url") or ""
        if not target_url:
            return False, "Missing URL for handicap-job offer"

        await page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        await asyncio.sleep(1.5)

        if "/account/postuler/oid/" in (target_url or "").lower():
            href = target_url
        else:
            href = await page.evaluate("""() => {
                const links = Array.from(document.querySelectorAll('a'));
                const match = links.find(a => (a.innerText || '').toLowerCase().includes('postuler') && a.href);
                return match ? match.href : '';
            }""")

        low_href = (href or "").lower()
        if "/r/" in low_href:
            await page.goto(href, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(2)
            if "talents-handicap.com" in (page.url or "").lower():
                from ats_handlers.talents_handicap_auto import TalentsHandicapHandler
                th_handler = TalentsHandicapHandler(self.candidate, self.cv_path)
                return await th_handler.apply(page, {**job, "apply_url": page.url, "url": page.url}, cover_letter_text)
            return False, f"Redirected to external partner portal requiring separate account: {page.url}"

        if "/account/postuler/oid/" not in low_href:
            return False, f"No active handicap-job postuler link found on {page.url}"

        if page.url != href:
            await page.goto(href, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.5)

        body_text = (await page.locator("body").inner_text()).lower()
        if (
            "votre candidature a été envoyée" in body_text
            or "déjà postulé" in body_text
            or "vous avez déjà postulé" in body_text
        ):
            return True, f"Confirmed Handicap-Job application on {page.url}"

        submit_btn = page.locator("button#candidature")
        if await submit_btn.count() > 0 and await submit_btn.is_visible():
            mot = page.locator("textarea#motivations")
            if await mot.count() > 0 and await mot.is_visible():
                if cover_letter_text and cover_letter_text.strip():
                    text_to_fill = cover_letter_text.strip()
                else:
                    title = job.get("title", "ce poste")
                    company = job.get("company", "votre entreprise")
                    full_name = self.candidate.get("full_name", "Javier Alejandro Monterroso Lopez")
                    school = self.candidate.get("school", "ECE OMNES")
                    text_to_fill = (
                        "Madame, Monsieur,\n\n"
                        f"Actuellement étudiant en Intelligence Artificielle et Développement Logiciel à {school} (Bac+3) "
                        "et fort de plus de 6 ans d'expérience en ingénierie logicielle (Python, FastAPI, LLMs et systèmes agentiques), "
                        f"je vous soumets ma candidature pour l'offre « {title} » au sein de {company}.\n\n"
                        "Je reste à votre entière disposition pour un entretien.\n\n"
                        f"Cordialement,\n{full_name}"
                    )
                await mot.fill(text_to_fill)

            await submit_btn.click()
            await asyncio.sleep(3)

            body_after = (await page.locator("body").inner_text()).lower()
            if "votre candidature a été envoyée" in body_after or "déjà postulé" in body_after:
                return True, f"Confirmed Handicap-Job submission on {page.url}"

        # Fallback verification in Mes Candidatures
        title = (job.get("title") or "").strip().lower()
        if title:
            await page.goto("https://www.handicap-job.com/account/candidatures", wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.5)
            cand_text = (await page.locator("#main-content, body").first.inner_text()).lower()
            if title in cand_text:
                return True, f"Verified in Handicap-Job Mes Candidatures: {href}"

        return False, f"Failed to submit or verify Handicap-Job application on {href}"
