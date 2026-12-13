"""
Handler for SAP SuccessFactors Recruiting & ContactRH redirectors
(*.contactrh.com, *.sapsf.eu, *.successfactors.eu, *.jobs.hr.cloud.sap,
jobs.servier.com, careers.capgemini.com, carrieres.generali.fr).
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler


def _load_env_creds() -> Tuple[str, str]:
    email = os.getenv("WORKDAY_EMAIL", "").strip()
    pw = os.getenv("WORKDAY_PASSWORD", "").strip()
    env_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/.env")
    if (not email or not pw) and env_path.exists():
        for line in env_path.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k == "WORKDAY_EMAIL" and not email:
                    email = v
                elif k == "WORKDAY_PASSWORD" and not pw:
                    pw = v
    return email, pw


class SuccessFactorsHandler(BaseATSHandler):
    ats_name = "SuccessFactors"
    domains = [
        "contactrh.com",
        "sapsf.eu",
        "sapsf.com",
        "successfactors.eu",
        "successfactors.com",
        "jobs.hr.cloud.sap",
        "jobs.servier.com",
        "careers.capgemini.com",
        "www.capgemini.com",
        "carrieres.generali.fr",
        "careers.essilorluxottica.com",
        "careers.curiumpharma.com",
        "jobs.atos.net",
        "jobsearch.alstom.com",
        "careers.ps-idemia.com",
        "talents.citeo.com",
        "jobs.engie.com",
    ]

    async def can_handle(self, domain: str, url: str) -> bool:
        u = url.lower()
        return any(d in domain or d in u for d in self.domains) or "/talentcommunity/apply/" in u

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading URL: {url}", flush=True)

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            if resp and resp.status == 404:
                return False, "SuccessFactors job closed (404)"
            await asyncio.sleep(3)

            body_low = (await page.locator("body").inner_text()).lower()
            if any(
                k in body_low
                for k in (
                    "déjà pourvu",
                    "n'est plus disponible",
                    "no longer available",
                    "plus ouverte",
                    "poste pourvu",
                    "cette offre a expiré",
                    "position has been filled",
                    "this position is no longer",
                )
            ):
                return False, "SuccessFactors job closed"

            # Dismiss cookie banner if present
            for c_sel in (
                "button#onetrust-accept-btn-handler",
                "button:has-text('Tout accepter')",
                "button:has-text('Accepter')",
                "button:has-text('Accept All')",
            ):
                try:
                    btn = page.locator(c_sel).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        await asyncio.sleep(0.8)
                        break
                except Exception:
                    pass

            # Click Apply / Postuler on the job detail page (handling 2-step RMK dropdown menus)
            if "jobreqcareer" in page.url.lower() or ("sapsf" not in page.url.lower() and "successfactors" not in page.url.lower()):
                import urllib.parse
                direct_tc = page.locator("a[href*='/talentcommunity/apply/']:visible").first
                if await direct_tc.count() > 0:
                    await direct_tc.click()
                    for _ in range(12):
                        await asyncio.sleep(1)
                        t = (await page.title()).lower()
                        if "loading" not in t and "/job/" not in page.url.lower():
                            break
                else:
                    apply_loc = page.locator(
                        "a[href*='careers.capgemini.com/job/']:visible, "
                        "a:has-text('Apply for this job'):visible, "
                        "a.apply:visible, button:has-text('Postuler'):visible, "
                        "a:has-text('Postuler'):visible, button:has-text('Apply now'):visible, "
                        "a:has-text('Apply now'):visible"
                    ).first
                    if await apply_loc.count() > 0:
                        href = await apply_loc.get_attribute("href")
                        if href and ("careers.capgemini.com" in href.lower() or "/talentcommunity/apply/" in href.lower()):
                            await page.goto(urllib.parse.urljoin(page.url, href), wait_until="domcontentloaded", timeout=35000)
                            await asyncio.sleep(4)
                        else:
                            await apply_loc.click()
                            await asyncio.sleep(1.5)
                            sub_apply = page.locator(
                                "a[href*='/talentcommunity/apply/']:visible, "
                                "a:has-text('Postuler maintenant'):visible, "
                                "a:has-text('Apply now'):visible, "
                                "a.dialogApplyBtn:visible"
                            ).first
                            if await sub_apply.count() > 0:
                                sub_href = await sub_apply.get_attribute("href")
                                if sub_href and ("/talentcommunity/apply/" in sub_href.lower() or "sapsf" in sub_href.lower() or "successfactors" in sub_href.lower()):
                                    await page.goto(urllib.parse.urljoin(page.url, sub_href), wait_until="domcontentloaded", timeout=35000)
                                    await asyncio.sleep(4)
                                else:
                                    await sub_apply.click()
                                    await asyncio.sleep(4)
                            else:
                                await asyncio.sleep(2.5)

            email, password = _load_env_creds()
            email = email or self.candidate["email"]

            # Case 1: Login wall (#username / #password)
            if await page.locator("input#username:visible").count() > 0 and await page.locator("input#password:visible").count() > 0:
                if password:
                    await page.locator("input#username:visible").first.fill(email)
                    await page.locator("input#password:visible").first.fill(password)
                    sub = page.locator("button[type='submit']:visible, button:has-text('Connexion'):visible, button:has-text('Sign In'):visible").first
                    if await sub.count() > 0:
                        await sub.click()
                        await asyncio.sleep(4)

                # If still on login page, need account creation / manual login
                if await page.locator("input#username:visible").count() > 0 and await page.locator("input#password:visible").count() > 0:
                    return False, f"SuccessFactors login required on {page.url}"

            # Case 2: Quick Apply / Account Creation + Apply form (#fbclc_userName / #fbqa_apply)
            if await page.locator("#fbqa_apply, #fbclc_userName").count() > 0:
                field_map = [
                    ("#fbclc_userName", email),
                    ("#fbclc_emailConf", email),
                    ("#fbclc_pwd", password),
                    ("#fbclc_pwdConf", password),
                    ("#fbclc_fName", self.candidate["first_name"]),
                    ("#fbclc_lName", self.candidate["last_name"]),
                    ("#tor__fcellPhone", self.candidate["phone_local"]),
                    ("#tor__fcity", self.candidate["city"]),
                    ("#tor__fzip", self.candidate["postal_code"]),
                ]
                for sel, val in field_map:
                    if not val:
                        continue
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and await loc.is_visible():
                        cur = (await loc.input_value()).strip()
                        if not cur:
                            await loc.fill(val)

                # Upload CV: try direct input[type='file'] first, else click SAP SF .addAttachments / _attachIcon
                if self.cv_path.exists():
                    f_inp = page.locator("input[type='file']").first
                    if await f_inp.count() > 0:
                        await f_inp.set_input_files(str(self.cv_path))
                        print(f"  [{self.ats_name}] CV uploaded: {self.cv_path.name}", flush=True)
                        await asyncio.sleep(2.5)
                    else:
                        up_btn = page.locator(
                            ".attachmentBtn .addAttachments:visible, "
                            "[id$=':_attachIcon']:visible, "
                            ".attachActions:visible, "
                            "button:has-text('Upload a Resume'):visible"
                        ).first
                        if await up_btn.count() > 0:
                            try:
                                async with page.expect_file_chooser(timeout=5000) as fc_info:
                                    await up_btn.click()
                                fc = await fc_info.value
                                await fc.set_files(str(self.cv_path))
                                print(f"  [{self.ats_name}] CV uploaded via file chooser: {self.cv_path.name}", flush=True)
                                await asyncio.sleep(3.5)
                            except Exception:
                                await asyncio.sleep(1.5)
                                f_inp2 = page.locator("input[type='file']").first
                                if await f_inp2.count() > 0:
                                    await f_inp2.set_input_files(str(self.cv_path))
                                    print(f"  [{self.ats_name}] CV uploaded in dialog: {self.cv_path.name}", flush=True)
                                    await asyncio.sleep(3.5)

                # Country <select id="fbclc_country"> and ALL SAP UI comboboxes (_selectButton)
                try:
                    c_sel = page.locator("select#fbclc_country:visible").first
                    if await c_sel.count() > 0:
                        await c_sel.select_option("FR")
                    sel_btns = page.locator("button[id$=':_selectButton']:visible")
                    btn_cnt = await sel_btns.count()
                    for bi in range(btn_cnt):
                        sel_btn = sel_btns.nth(bi)
                        btn_id = await sel_btn.get_attribute("id") or ""
                        inp_id = btn_id.replace(":_selectButton", ":_input")
                        cur_inp = page.locator(f"input[id='{inp_id}']").first
                        if await cur_inp.count() > 0 and (await cur_inp.input_value()).strip():
                            continue
                        lbl = (await sel_btn.evaluate("e => (e.closest('tr, div.field, div.row, li, fieldset')?.innerText || '')")).lower()
                        if any(k in lbl for k in ("country", "pays")):
                            kws = ["France"]
                        elif any(k in lbl for k in ("hear", "source", "connu", "comment")):
                            kws = ["LinkedIn", "Job Board", "Internet", "Website"]
                        elif any(k in lbl for k in ("already worked", "former", "ancien", "déjà travaillé", "rqth", "handicap", "disability", "sponsor", "visa")):
                            kws = ["No", "Non"]
                        elif any(k in lbl for k in ("gender", "genre", "sexe")):
                            kws = ["Male", "Homme", "Man", "Prefer not", "I do not"]
                        else:
                            kws = ["Yes", "Oui", "No", "Non"]

                        await sel_btn.scroll_into_view_if_needed()
                        await sel_btn.click()
                        await asyncio.sleep(0.6)
                        picked = False
                        for kw in kws:
                            opt = page.locator(
                                f"div[role='listbox'] [role='option']:has-text('{kw}'):visible, "
                                f"ul.dropdown-menu li:has-text('{kw}'):visible, "
                                f"li:text-is('{kw}'):visible, "
                                f"[role='option']:has-text('{kw}'):visible, "
                                f"li:has-text('{kw}'):visible"
                            ).first
                            if await opt.count() > 0:
                                await opt.click()
                                picked = True
                                await asyncio.sleep(0.4)
                                break
                        if not picked:
                            opt = page.locator("div[role='listbox'] [role='option']:visible, ul.dropdown-menu li:visible, ul li[role='option']:visible").first
                            if await opt.count() > 0:
                                await opt.click()
                                await asyncio.sleep(0.4)
                except Exception:
                    pass

                # Data privacy modal (#dataPrivacyId -> Accepter inside #sfOverlayMgr)
                try:
                    priv_link = page.locator("a#dataPrivacyId:visible").first
                    if await priv_link.count() > 0:
                        await priv_link.click()
                        await asyncio.sleep(1.5)
                        acc_btn = page.locator(
                            "#sfOverlayMgr button:has-text('Oui'):visible, "
                            "#sfOverlayMgr button:has-text('Yes'):visible, "
                            "#sfOverlayMgr button:has-text('Accepter'):visible, "
                            "#sfOverlayMgr button:has-text('Accept'):visible, "
                            "#sfOverlayMgr button:has-text('OK'):visible, "
                            "#sfOverlayMgr input[value*='Accepter']:visible"
                        ).first
                        if await acc_btn.count() > 0:
                            await acc_btn.click()
                            await asyncio.sleep(1.5)
                except Exception:
                    pass

                # Fill remaining visible empty textareas (e.g. tor__fcustAvailability)
                try:
                    tas = page.locator("textarea:visible")
                    for i in range(await tas.count()):
                        ta = tas.nth(i)
                        if not (await ta.input_value()).strip():
                            await ta.fill("Disponible immédiatement à partir de janvier 2027 pour un stage de 6 mois à temps plein.")
                except Exception:
                    pass

                # Privacy / consent checkboxes (not marketing if avoidable, or required ones)
                try:
                    cbs = page.locator("input[type='checkbox']:visible")
                    for i in range(await cbs.count()):
                        cb = cbs.nth(i)
                        cb_id = (await cb.get_attribute("id") or "").lower()
                        if cb_id == "fbclc_emailenabled":
                            continue
                        if not await cb.is_checked():
                            await cb.check()
                except Exception:
                    pass

                # Check for visible CAPTCHA before submit
                has_cap = await page.evaluate("""() => {
                    return Array.from(document.querySelectorAll("iframe[src*='recaptcha' i], iframe[src*='hcaptcha' i], iframe[src*='turnstile' i]"))
                        .some(f => f.getBoundingClientRect().width > 50);
                }""")
                if has_cap:
                    return False, f"SuccessFactors Captcha detected on {page.url}"

                apply_btn = page.locator("#fbqa_apply:visible, button:has-text('Postuler'):visible, button:has-text('Apply'):visible").first
                if await apply_btn.count() > 0:
                    await apply_btn.click()
                    await asyncio.sleep(5)
                    txt = (await page.locator("body").inner_text()).lower()
                    if any(k in txt for k in ("candidature a été envoyée", "merci pour votre candidature", "application has been submitted", "thank you for applying", "confirmation")):
                        return True, f"Confirmed SuccessFactors submission ({page.url})"
                    if any(k in txt for k in ("mot de passe à usage unique", "code confidentiel", "one-time password", "verification code")):
                        return False, f"SuccessFactors email verification code required on {page.url}"

                return False, f"SuccessFactors form requires manual review on {page.url}"

            return False, f"SuccessFactors page requires manual review on {page.url}"
        except Exception as e:
            return False, str(e)
