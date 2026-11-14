"""
Specialized ATS Handler for www.talents-handicap.com.
Handles authentication via persisted portal credentials, completes internal
candidature forms (/postuler/salon/offre-emploi/candidature/<cid>), detects
external employer ATS redirects (/externev2/<cid>), and verifies submissions
in Mes candidatures (/cms/candidatures/).
"""

import asyncio
import re
from typing import Dict, Any, Tuple
from playwright.async_api import Page

from ats_handlers.base_handler import BaseATSHandler


class TalentsHandicapHandler(BaseATSHandler):
    ats_name = "TalentsHandicap"
    domains = ["talents-handicap.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "talents-handicap.com" in (domain or "").lower() or "talents-handicap.com" in (url or "").lower()

    async def ensure_logged_in(self, page: Page) -> bool:
        try:
            if "talents-handicap.com" not in (page.url or "").lower():
                await page.goto("https://www.talents-handicap.com/dashboard/", wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(1.5)

            if await page.locator('a[href*="/security/logout"]').count() > 0:
                return True

            creds = self.candidate.get("portal_credentials", {}).get("talents-handicap.com", {})
            login_url = creds.get("login_url", "https://www.talents-handicap.com/security/login")
            email = creds.get("email", self.candidate.get("email", "jvmonteros98@gmail.com"))
            password = creds.get("password", "K1PQLAQxKxw4sE$")

            await page.goto(login_url, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.5)

            if await page.locator('a[href*="/security/logout"]').count() > 0:
                return True

            email_input = page.locator("input#inputEmail:visible").first
            pwd_input = page.locator("input#inputPassword:visible").first
            if await email_input.count() > 0 and password:
                await email_input.fill(email)
                await pwd_input.fill(password)
                await page.locator('button[name="log-in"]:visible').first.click()
                await asyncio.sleep(3)

            return await page.locator('a[href*="/security/logout"]').count() > 0 or "/dashboard" in (page.url or "").lower()
        except Exception as e:
            print(f"  ⚠️ [TalentsHandicap] Error durante login: {e}", flush=True)
            return False

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        logged_in = await self.ensure_logged_in(page)
        if not logged_in:
            return False, "Failed to authenticate on talents-handicap.com"

        target_url = job.get("apply_url") or job.get("url") or ""
        if not target_url:
            return False, "Missing URL for talents-handicap offer"

        await page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        await asyncio.sleep(1.5)

        if "/postuler/salon/offre-emploi/candidature/" in target_url.lower():
            href = target_url
        else:
            href = await page.evaluate("""() => {
                const links = Array.from(document.querySelectorAll('a'));
                const vis = links.find(a => (a.innerText || '').toLowerCase().includes('postuler') && a.getBoundingClientRect().height > 0 && a.href);
                if (vis) return vis.href;
                const anyMatch = links.find(a => (a.innerText || '').toLowerCase().includes('postuler') && a.href);
                return anyMatch ? anyMatch.href : '';
            }""")

        low_href = (href or "").lower()
        if "/externev2/" in low_href:
            html = await page.evaluate("""async (u) => {
                const r = await fetch(u);
                return await r.text();
            }""", href)
            m = re.search(r'window\.location\.href\s*=\s*"([^"]+)"', html or "")
            ext_url = m.group(1) if m else href
            return False, f"Redirected from Talents-Handicap to external employer ATS: {ext_url}"

        if "/postuler/salon/offre-emploi/candidature/" in low_href:
            if page.url != href:
                await page.goto(href, wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(1.5)

            if await page.locator("form.dashboard-formular").count() > 0:
                await page.evaluate("""() => {
                    const form = document.querySelector('form.dashboard-formular');
                    if (!form) return;

                    const groups = {};
                    for (const r of form.querySelectorAll('input[type="radio"]')) {
                        if (!r.name || !r.name.startsWith('question-')) continue;
                        groups[r.name] = groups[r.name] || [];
                        const lbl = r.id ? form.querySelector('label[for="' + r.id + '"]') : null;
                        const txt = ((lbl ? lbl.innerText : '') || (r.parentElement ? r.parentElement.innerText : '') || '').toLowerCase();
                        groups[r.name].push({el: r, txt});
                    }

                    for (const items of Object.values(groups)) {
                        const isLang = items.some(i => i.txt.includes('courant') || i.txt.includes('b1-b2'));
                        const isEdu = items.some(i => i.txt.includes('bac+2/3/4') || i.txt.includes('bac+5'));
                        let picked = null;
                        if (isLang) {
                            picked = items.find(i => i.txt.includes('courant')) || items.find(i => i.txt.includes('b1-b2'));
                        } else if (isEdu) {
                            picked = items.find(i => i.txt.includes('bac+2/3/4')) || items.find(i => i.txt.includes('bac+3'));
                        }
                        if (picked) {
                            picked.el.checked = true;
                            picked.el.dispatchEvent(new Event('change', {bubbles: true}));
                        }
                    }

                    const cv = form.querySelector('input[name="flexCV"]:not([value="-1"])');
                    if (cv) {
                        cv.checked = true;
                        cv.dispatchEvent(new Event('change', {bubbles: true}));
                    }
                }""")

                mot = page.locator("textarea#candidature_motivation")
                if await mot.count() > 0:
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
                            f"je vous soumets ma candidature pour le poste « {title} » ({company}).\n\n"
                            "Je reste à votre entière disposition pour un entretien.\n\n"
                            f"Cordialement,\n{full_name}"
                        )
                    await mot.fill(text_to_fill)

                disp = page.locator("textarea#candidature_disponibilites")
                if await disp.count() > 0:
                    await disp.fill("Disponible du lundi au vendredi selon vos créneaux pour un entretien téléphonique ou visio.")

                await page.locator("button#btn-postuler").click()
                await asyncio.sleep(3)

                if "/postuler/salon/offre-emploi/candidature/" not in (page.url or "").lower():
                    return True, f"Confirmed Talents-Handicap submission on {href}"

        # Fallback verification in Mes candidatures
        title = (job.get("title") or "").strip().lower()
        await page.goto("https://www.talents-handicap.com/cms/candidatures/", wait_until="domcontentloaded", timeout=25000)
        await asyncio.sleep(1.5)
        cand_text = (await page.locator("body").inner_text()).lower()
        if title and title in cand_text and "en attente" in cand_text:
            return True, f"Verified in Talents-Handicap Mes candidatures: {href or target_url}"

        return False, f"Failed to submit or verify Talents-Handicap application on {href or target_url}"
