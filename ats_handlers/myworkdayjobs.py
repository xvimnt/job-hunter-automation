"""
Generic Workday (*.myworkdayjobs.com) multi-step application handler.
Supports authenticated candidate flows across French & English Workday tenants.
"""

import asyncio
import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from playwright.async_api import Page

from ats_handlers.base_handler import BaseATSHandler

BASE_DIR = Path("/Users/xvimnt/.local/share/job-hunter-agent")
ENV_PATH = BASE_DIR / ".env"


CLOSED_MARKERS = (
    "la page que vous recherchez n'existe pas",
    "the page you are looking for doesn't exist",
    "job you are looking for is no longer available",
    "posting is no longer available",
    "job is no longer available",
    "cette offre n'est plus disponible",
    "l'offre n'est plus disponible",
)

ALREADY_APPLIED_MARKERS = (
    "vous avez déjà postulé",
    "vous avez postulé à cet emploi",
    "afficher la candidature",
    "voir ma candidature",
    "you have already applied",
    "you applied to this job",
    "you have applied to this job",
    "view my application",
    "view application",
)

CONFIRMATION_MARKERS = (
    "candidature a été soumise",
    "candidature a bien été envoyée",
    "candidature envoyée",
    "candidature soumise",
    "votre candidature a bien été enregistrée",
    "votre candidature a bien été transmise",
    "votre candidature a été reçue",
    "nous avons bien reçu votre candidature",
    "merci d'avoir postulé",
    "merci pour votre candidature",
    "félicitations",
    "congratulations",
    "application submitted",
    "thank you for applying",
    "your application has been received",
)


class MyWorkdayJobsHandler(BaseATSHandler):
    """Reusable Playwright handler for *.myworkdayjobs.com portals."""

    ats_name = "MyWorkdayJobs"
    domains = ["myworkdayjobs.com", "hitachirail.com"]
    APPLY_OR_CONTINUE_SELECTOR = (
        "[data-automation-id='adventureButton'], "
        "[data-automation-id='continueButton'], "
        "a:has-text('Continue Application'), button:has-text('Continue Application'), "
        "a:has-text('Poursuivre'), button:has-text('Poursuivre'), "
        "a:has-text('Postuler'), button:has-text('Postuler'), "
        "a:has-text('Apply'), button:has-text('Apply')"
    )

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain.lower() or d in url.lower() for d in self.domains)

    async def _dismiss_cookies(self, page: Page):
        selectors = [
            "button[data-automation-id='legalNoticeAcceptButton']",
            "button#onetrust-accept-btn-handler",
            "button:has-text('Tout accepter')",
            "button:has-text('Accepter')",
            "button:has-text('Accept Cookies')",
            "button:has-text('Accept')",
        ]
        for sel in selectors:
            try:
                btn = page.locator(sel).first
                if await btn.count() > 0 and await btn.is_visible():
                    await btn.click(timeout=2000)
                    await asyncio.sleep(0.5)
                    break
            except Exception:
                pass

    async def _has_captcha(self, page: Page) -> bool:
        try:
            cnt = await page.locator(
                "iframe[src*='recaptcha' i]:visible, iframe[src*='hcaptcha' i]:visible, "
                "iframe[src*='turnstile' i]:visible, iframe[title*='captcha' i]:visible, "
                "iframe[title*='challenge' i]:visible"
            ).count()
            if cnt > 0:
                return True
            body_low = (await page.locator("body").inner_text()).lower()
            if "security check" in body_low and "support id:" in body_low:
                return True
            return False
        except Exception:
            return False

    async def _is_login_wall(self, page: Page) -> bool:
        cur = page.url.lower()
        if "/login" in cur or "/createaccount" in cur:
            return True
        try:
            if await page.locator("input[type='password']:visible").count() > 0:
                return True
            if (
                await page.locator(
                    "[data-automation-id='signInContent']:visible, "
                    "[data-automation-id='SignInWithEmailButton']:visible, "
                    "[data-automation-id='createAccountSubmitButton']:visible, "
                    "[data-automation-id='signInSubmitButton']:visible"
                ).count()
                > 0
            ):
                return True
        except Exception:
            pass
        return False

    def _load_workday_credentials(self) -> Tuple[str, str]:
        """Load Workday email and password from environment or .env without shell expansion."""
        email = os.environ.get("WORKDAY_EMAIL", "").strip()
        password = os.environ.get("WORKDAY_PASSWORD", "")
        if email and password:
            return email, password
        if ENV_PATH.exists():
            for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                if key == "WORKDAY_EMAIL" and not email:
                    email = val.strip()
                elif key == "WORKDAY_PASSWORD" and not password:
                    password = val.rstrip("\r\n")
        return email, password

    async def _save_tenant_cookies(self, page: Page, domain: str):
        """Persist authenticated tenant cookies to workday_<slug>_cookies_backup.json."""
        try:
            host = domain.split(":")[0].lower()
            slug = host.split(".wd")[0].split(".")[0].replace("-", "_")
            if not slug:
                return
            all_cookies = await page.context.cookies()
            filtered = [c for c in all_cookies if host in (c.get("domain") or "").lower()]
            if filtered:
                out_file = BASE_DIR / f"workday_{slug}_cookies_backup.json"
                out_file.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
                print(f"[{self.ats_name}] Saved {len(filtered)} cookies to {out_file.name}", flush=True)
        except Exception as e:
            print(f"[{self.ats_name}] Warning saving cookies for {domain}: {e}", flush=True)

    async def _click_auth_submit(self, page: Page, btn_sel: str, container_sel: str):
        """Click Workday submit button (or its click_filter overlay) with force=True."""
        for sel in (btn_sel, f"{container_sel} [data-automation-id='click_filter']"):
            try:
                loc = page.locator(sel).first
                if await loc.count() > 0:
                    await loc.click(force=True, timeout=5000)
                    await asyncio.sleep(1.0)
                    if not await self._is_login_wall(page):
                        return
            except Exception:
                pass

    async def _auto_authenticate(self, page: Page, domain: str) -> Tuple[bool, str]:
        """Automatically sign in to Workday or create a candidate account when prompted."""
        email, password = self._load_workday_credentials()
        if not email or not password:
            return False, f"Workday login required on {domain}"

        await self._dismiss_cookies(page)
        if await self._has_captcha(page):
            return False, f"Workday CAPTCHA detected on {domain}"

        # 0. Some tenants (Pernod Ricard, Valeo) show SSO + "Sign in with email" gate first
        try:
            email_gate_btn = page.locator("[data-automation-id='SignInWithEmailButton']:visible").first
            if await email_gate_btn.count() > 0:
                print(f"[{self.ats_name}] Clicking 'Sign in with email' gate on {domain}...", flush=True)
                await email_gate_btn.click(timeout=5000)
                await asyncio.sleep(2.5)
                await self._wait_loading(page, 6000)
        except Exception as e:
            print(f"[{self.ats_name}] SignInWithEmailButton note on {domain}: {e}", flush=True)

        # If tenant opened directly on Create Account view, switch to Sign In first
        try:
            if (
                await page.locator("[data-automation-id='verifyPassword']:visible").count() > 0
                and await page.locator("[data-automation-id='signInLink']:visible").count() > 0
            ):
                await page.locator("[data-automation-id='signInLink']:visible").first.click(timeout=5000)
                await asyncio.sleep(2.0)
                await self._wait_loading(page, 6000)
        except Exception:
            pass

        # 1. Try Sign In first unless already directly on Create Account
        if "/createaccount" not in page.url.lower():
            try:
                email_inp = page.locator("[data-automation-id='email']:visible, input[type='email']:visible").first
                pw_inp = page.locator("[data-automation-id='password']:visible, input[type='password']:visible").first
                if await email_inp.count() > 0 and await pw_inp.count() > 0:
                    print(f"[{self.ats_name}] Attempting auto sign-in on {domain}...", flush=True)
                    await email_inp.fill(email)
                    await pw_inp.fill(password)
                    await self._click_auth_submit(
                        page,
                        "[data-automation-id='signInSubmitButton']",
                        "[data-automation-id='signInContent']",
                    )
                    await asyncio.sleep(4.0)
                    await self._wait_loading(page, 8000)
                    if not await self._is_login_wall(page):
                        await self._save_tenant_cookies(page, domain)
                        print(f"[{self.ats_name}] Auto sign-in succeeded on {domain}", flush=True)
                        return True, "Signed in"
                    post_signin_body = (await page.locator("body").inner_text()).lower()
                    if any(
                        m in post_signin_body
                        for m in (
                            "verify your account",
                            "verification email",
                            "resend account verification",
                            "vérifier votre compte",
                            "vérifier votre adresse",
                            "e-mail de vérification",
                        )
                    ):
                        return False, f"Workday email verification required on {domain}"
            except Exception as e:
                print(f"[{self.ats_name}] Auto sign-in attempt note on {domain}: {e}", flush=True)

        if await self._has_captcha(page):
            return False, f"Workday CAPTCHA detected on {domain}"

        # 2. Fallback to Create Account
        try:
            create_link = page.locator("[data-automation-id='createAccountLink']:visible").first
            if await create_link.count() > 0:
                print(f"[{self.ats_name}] Falling back to auto create-account on {domain}...", flush=True)
                await create_link.click(timeout=5000)
                await asyncio.sleep(2.5)
                await self._wait_loading(page, 6000)

            email_inp = page.locator("[data-automation-id='email']:visible, input[type='email']:visible").first
            pw_inp = page.locator("[data-automation-id='password']:visible").first
            vpw_inp = page.locator("[data-automation-id='verifyPassword']:visible").first
            if await email_inp.count() > 0 and await pw_inp.count() > 0 and await vpw_inp.count() > 0:
                await email_inp.fill(email)
                await pw_inp.fill(password)
                await vpw_inp.fill(password)

                cb = page.locator(
                    "[data-automation-id='createAccountCheckbox'], "
                    "[data-automation-id='createAccountContent'] input[type='checkbox']"
                ).first
                if await cb.count() > 0:
                    try:
                        if not await cb.is_checked():
                            await cb.check(force=True)
                    except Exception:
                        pass

                await self._click_auth_submit(
                    page,
                    "[data-automation-id='createAccountSubmitButton']",
                    "[data-automation-id='createAccountContent']",
                )
                await asyncio.sleep(5.0)
                await self._wait_loading(page, 10000)

                if not await self._is_login_wall(page):
                    await self._save_tenant_cookies(page, domain)
                    print(f"[{self.ats_name}] Account created & signed in on {domain}", flush=True)
                    return True, "Account created & signed in"
        except Exception as e:
            print(f"[{self.ats_name}] Auto create-account note on {domain}: {e}", flush=True)

        if await self._has_captcha(page):
            return False, f"Workday CAPTCHA detected on {domain}"

        body_lower = ""
        try:
            body_lower = (await page.locator("body").inner_text()).lower()
        except Exception:
            pass
        if any(
            m in body_lower
            for m in (
                "verify your email",
                "vérifier votre adresse",
                "check your email",
                "vérifiez votre boîte",
                "verification email",
                "confirmer votre adresse",
            )
        ):
            return False, f"Workday email verification required on {domain}"

        errs = await self._collect_errors(page)
        return False, f"Workday auto-auth failed on {domain}: {errs}"

    async def _check_confirmation(self, page: Page, body_lower: str) -> bool:
        try:
            if (
                await page.locator(
                    "[data-automation-id='congratulationsPopup'], "
                    "[data-automation-id='applicationSubmitted']"
                ).count()
                > 0
            ):
                return True
        except Exception:
            pass
        return any(m in body_lower for m in CONFIRMATION_MARKERS)

    async def _safe_fill_if_needed(self, page: Page, selector: str, value: str, only_if_empty: bool = False):
        if not value:
            return
        try:
            loc = page.locator(selector).first
            if await loc.count() == 0 or not await loc.is_visible():
                return
            current = (await loc.input_value()).strip()
            if only_if_empty and current:
                return
            if current != value:
                await loc.fill(value)
                await loc.dispatch_event("blur")
        except Exception:
            pass

    async def _select_listbox_option(self, page: Page, btn_selector: str, preferred_keywords: List[str]):
        try:
            btn = page.locator(btn_selector).first
            if await btn.count() == 0 or not await btn.is_visible():
                return
            current_txt = (await btn.inner_text()).strip().lower()
            if any(kw.lower() in current_txt for kw in preferred_keywords):
                return
            await btn.click(timeout=3000)
            await asyncio.sleep(0.8)
            options = page.locator("[role='option']:visible, ul[role='listbox'] li:visible")
            cnt = await options.count()
            if cnt == 0:
                await page.keyboard.press("Escape")
                return
            picked = False
            for kw in preferred_keywords:
                for idx in range(cnt):
                    opt = options.nth(idx)
                    txt = (await opt.inner_text()).strip().lower()
                    if kw.lower() in txt:
                        await opt.click(timeout=3000)
                        picked = True
                        break
                if picked:
                    break
            if not picked:
                for idx in range(cnt):
                    opt = options.nth(idx)
                    txt = (await opt.inner_text()).strip().lower()
                    if "sélectionnez" not in txt and "select one" not in txt:
                        await opt.click(timeout=3000)
                        picked = True
                        break
            await asyncio.sleep(0.4)
        except Exception:
            pass

    async def _fill_prompt_search(self, page: Page, field_aid: str, input_sel: str, queries: List[str]):
        """Select a value in a Workday prompt/multi-select searchable field."""
        selected_loc = page.locator(
            f"[data-automation-id='{field_aid}'] [data-automation-id='selectedItemList'] li"
        )
        try:
            if await selected_loc.count() > 0:
                return
            inp = page.locator(input_sel).first
            if await inp.count() == 0 or not await inp.is_visible():
                return

            for q in queries:
                await inp.click(timeout=3000)
                await asyncio.sleep(0.3)
                await inp.fill("")
                await inp.type(q, delay=25)
                await inp.press("Enter")
                await asyncio.sleep(1.5)

                # Drill down / click matching promptOption (up to 2 levels for categorized sources)
                for _ in range(2):
                    if await selected_loc.count() > 0:
                        return
                    opts = page.locator(
                        "[data-automation-id='promptOption']:visible, [role='option']:visible"
                    )
                    cnt = await opts.count()
                    if cnt == 0:
                        break
                    target = opts.first
                    q_low = q.lower()
                    word_pat = re.compile(rf"\b{re.escape(q_low)}\b")
                    for i in range(cnt):
                        t = (await opts.nth(i).inner_text()).strip().lower()
                        if word_pat.search(t):
                            target = opts.nth(i)
                            break
                    else:
                        for i in range(cnt):
                            t = (await opts.nth(i).inner_text()).strip().lower()
                            if q_low in t:
                                target = opts.nth(i)
                                break
                    await target.click(timeout=3000)
                    await asyncio.sleep(0.8)
                    if await selected_loc.count() > 0:
                        return

            # Fallback: open menu with empty query and drill down into first available category/option
            if await selected_loc.count() == 0:
                await inp.click(timeout=3000)
                await inp.fill("")
                await inp.press("Enter")
                await asyncio.sleep(1.2)
                for _ in range(3):
                    if await selected_loc.count() > 0:
                        return
                    opts = page.locator("[data-automation-id='promptOption']:visible, [role='option']:visible")
                    if await opts.count() == 0:
                        break
                    await opts.first.click(timeout=3000)
                    await asyncio.sleep(0.8)
        except Exception:
            pass

    def _pick_yes_or_no_for_question(self, label_lower: str) -> str:
        """Decide whether a question expects Oui/Yes vs Non/No."""
        negative_markers = (
            "ancien salarié",
            "former employee",
            "previous worker",
            "worked for",
            "déjà travaillé",
            "sponsor",
            "visa sponsorship",
            "besoin d'un visa",
            "rqth",
            "handicap",
            "disability",
            "conflit d'intérêt",
            "conflict of interest",
            "non-compete",
            "clause de non-concurrence",
            "lien de parenté",
            "relatives",
            "famille dans l'entreprise",
        )
        if any(m in label_lower for m in negative_markers):
            return "no"
        return "yes"

    def _pick_keywords_for_dropdown(self, label_lower: str) -> List[str]:
        if any(k in label_lower for k in ("téléphon", "phone type", "device")):
            return ["mobile", "portable", "cell"]
        if any(k in label_lower for k in ("pays", "country")):
            return ["france"]
        if any(k in label_lower for k in ("civil", "genre", "gender", "sexe")):
            return ["monsieur", "homme", "male", "m.", "prefer not", "ne souhaite pas"]
        if any(k in label_lower for k in ("handicap", "disability", "veteran", "vétéran")):
            return ["non", "no", "ne souhaite pas", "prefer not"]
        if any(k in label_lower for k in ("anglais", "english", "français", "french", "langue", "language")):
            return ["courant", "c1", "c2", "fluent", "advanced", "avancé", "bilingue", "oui", "yes"]
        if any(k in label_lower for k in ("niveau d'études", "diplôme", "diploma", "education", "degree")):
            return ["bac+3", "bac +3", "licence", "bachelor", "master", "bac+4", "bac+5"]
        if any(k in label_lower for k in ("sponsor", "visa")):
            return ["non", "no"]
        if self._pick_yes_or_no_for_question(label_lower) == "no":
            return ["non", "no", "false"]
        return ["oui", "yes", "france", "courant", "bac+3", "licence"]

    async def _fill_my_info_step(self, page: Page):
        await self._fill_prompt_search(
            page,
            "formField-source",
            "input#source--source",
            ["LinkedIn", "Job Board", "Site d'emploi", "Site carrière"],
        )

        # Previous worker radio button
        try:
            prev_radios = page.locator("input[type='radio'][name='candidateIsPreviousWorker']")
            if await prev_radios.count() > 0:
                target_no = page.locator(
                    "input[type='radio'][name='candidateIsPreviousWorker'][value='false']"
                ).first
                if await target_no.count() > 0:
                    await target_no.check(force=True)
                else:
                    await prev_radios.last.check(force=True)
        except Exception:
            pass

        await self._select_listbox_option(page, "button#country--country", ["france"])
        await self._select_listbox_option(page, "button#name--legalName--title", ["mr.", "mr", "monsieur", "m."])
        await self._safe_fill_if_needed(page, "input#name--legalName--firstName", self.candidate.get("first_name", ""))
        await self._safe_fill_if_needed(page, "input#name--legalName--lastName", self.candidate.get("last_name", ""))

        # Split street number/name if French Workday exposes addressLine3 ("Numéro dans la voie")
        line3_loc = page.locator("input#address--addressLine3").first
        if await line3_loc.count() > 0 and await line3_loc.is_visible():
            await self._safe_fill_if_needed(page, "input#address--addressLine3", "9", only_if_empty=True)
            await self._safe_fill_if_needed(page, "input#address--addressLine1", "Rue De L'Abreuvoir", only_if_empty=True)
        else:
            await self._safe_fill_if_needed(page, "input#address--addressLine1", self.candidate.get("address", ""), only_if_empty=True)

        await self._safe_fill_if_needed(page, "input#address--city", self.candidate.get("city", ""), only_if_empty=True)
        await self._safe_fill_if_needed(page, "input#address--postalCode", self.candidate.get("postal_code", ""), only_if_empty=True)

        await self._safe_fill_if_needed(
            page,
            "input#emailAddress--emailAddress, input[name='emailAddress']",
            self.candidate.get("email", ""),
            only_if_empty=True,
        )

        await self._select_listbox_option(page, "button#phoneNumber--phoneType", ["mobile", "portable", "cell"])

        # Country phone code multi-select if France not already chosen
        try:
            cc_list = page.locator(
                "[data-automation-id='formField-countryPhoneCode'] [data-automation-id='selectedItemList']"
            )
            cc_txt = (await cc_list.inner_text()).lower() if await cc_list.count() > 0 else ""
            if "france" not in cc_txt:
                await self._fill_prompt_search(
                    page,
                    "formField-countryPhoneCode",
                    "input#phoneNumber--countryPhoneCode",
                    ["France (+33)", "France"],
                )
        except Exception:
            pass

        await self._safe_fill_if_needed(
            page,
            "input#phoneNumber--phoneNumber",
            self.candidate.get("phone_local", "0753425809"),
            only_if_empty=True,
        )

    async def _fill_prompt_or_text(
        self,
        page: Page,
        field_aid: str,
        input_sel: str,
        queries: List[str],
        fallback_text: str,
    ):
        """Fill a Workday field that may be a searchable prompt or a plain text input."""
        selected_loc = page.locator(
            f"[data-automation-id='{field_aid}'] [data-automation-id='selectedItemList'] li"
        )
        try:
            if await selected_loc.count() > 0:
                return
            inp = page.locator(f"{input_sel}:visible").first
            if await inp.count() == 0:
                return
            has_selected_list = (
                await page.locator(f"[data-automation-id='{field_aid}'] [data-automation-id='selectedItemList']").count() > 0
            )
            current_val = (await inp.input_value()).strip()
            if current_val and not has_selected_list:
                return

            saw_options = False
            for q in queries:
                await inp.click(timeout=3000)
                await asyncio.sleep(0.2)
                await inp.fill(q)
                await inp.press("Enter")
                await asyncio.sleep(1.2)

                for _ in range(2):
                    if await selected_loc.count() > 0:
                        return
                    opts = page.locator(
                        "[data-automation-id='promptOption']:visible, [role='option']:visible"
                    )
                    cnt = await opts.count()
                    if cnt == 0:
                        break
                    saw_options = True
                    target = opts.first
                    q_low = q.lower()
                    word_pat = re.compile(rf"\b{re.escape(q_low)}\b")
                    for i in range(cnt):
                        t = (await opts.nth(i).inner_text()).strip().lower()
                        if word_pat.search(t):
                            target = opts.nth(i)
                            break
                    else:
                        for i in range(cnt):
                            t = (await opts.nth(i).inner_text()).strip().lower()
                            if q_low in t:
                                target = opts.nth(i)
                                break
                    await target.click(timeout=3000)
                    await asyncio.sleep(0.7)
                    if await selected_loc.count() > 0:
                        return

            if not saw_options and await selected_loc.count() == 0:
                await inp.fill(fallback_text)
                await inp.dispatch_event("blur")
        except Exception:
            pass

    async def _fill_my_experience_step(self, page: Page):
        # Upload CV only if no PDF is already attached
        if self.cv_path.exists():
            try:
                existing_items = await page.locator("[data-automation-id='file-upload-item']").all_inner_texts()
                has_pdf = any(".pdf" in txt.lower() for txt in existing_items)
                if not has_pdf:
                    file_inp = page.locator(
                        "[data-automation-id='file-upload-input-ref'], input[type='file']"
                    ).first
                    if await file_inp.count() > 0:
                        await file_inp.set_input_files(str(self.cv_path))
                        await asyncio.sleep(3.5)
            except Exception as e:
                print(f"[{self.ats_name}] CV upload warning: {e}", flush=True)

        # Education fields (when present/required on My Experience)
        await self._fill_prompt_or_text(
            page,
            "formField-school",
            "input[id$='--school']",
            ["ECE Paris", "ECE", "OMNES", "Other", "Autre"],
            "ECE Paris",
        )
        await self._select_listbox_option(
            page,
            "button[id$='--degree']",
            ["bachelor", "licence", "bac+3", "bac +3", "engineer", "ingénieur", "master"],
        )
        await self._fill_prompt_or_text(
            page,
            "formField-fieldOfStudy",
            "input[id$='--fieldOfStudy']",
            ["Computer Science", "Artificial Intelligence", "Informatique", "Engineering"],
            "Computer Science",
        )
        for yr_sel, yr_val in (
            ("input[id*='firstYearAttended'][data-automation-id='dateSectionYear-input']:visible", "2023"),
            ("input[id*='lastYearAttended'][data-automation-id='dateSectionYear-input']:visible", "2027"),
        ):
            await self._safe_fill_if_needed(page, yr_sel, yr_val, only_if_empty=True)

        linkedin_url = self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt")
        await self._safe_fill_if_needed(
            page,
            "input[data-automation-id='linkedinQuestion'], input[name*='linkedin' i], input[id*='linkedin' i]",
            linkedin_url,
            only_if_empty=True,
        )

    async def _get_field_label(self, el_locator) -> str:
        try:
            txt = await el_locator.evaluate(
                """(el) => {
                    const ff = el.closest('[data-automation-id^="formField"], fieldset');
                    if (ff) {
                        const lbl = ff.querySelector('label, legend, p, span');
                        if (lbl && lbl.innerText) return lbl.innerText.trim();
                        return (ff.innerText || '').trim().slice(0, 140);
                    }
                    const id = el.id || '';
                    if (id) {
                        const l = document.querySelector('label[for="' + CSS.escape(id) + '"]');
                        if (l && l.innerText) return l.innerText.trim();
                    }
                    return el.getAttribute('aria-label') || el.getAttribute('name') || '';
                }"""
            )
            return (txt or "").strip().lower()
        except Exception:
            return ""

    async def _fill_questions_and_disclosures(self, page: Page, cover_letter_text: str):
        # 1. Dropdown listbox buttons that still say Select One / Sélectionnez une valeur
        buttons = page.locator("button[aria-haspopup='listbox']:visible")
        btn_count = await buttons.count()
        for i in range(btn_count):
            btn = buttons.nth(i)
            try:
                bid = await btn.get_attribute("id") or ""
                if bid in ("languageSelectorButton", "settingsSelectorButton", "accountSettingsButton"):
                    continue
                cur_txt = (await btn.inner_text()).strip().lower()
                if "sélectionnez" not in cur_txt and "select" not in cur_txt and cur_txt != "":
                    continue
                label = await self._get_field_label(btn)
                if not label:
                    label = (await btn.get_attribute("aria-label") or "").strip().lower()
                elif "gender" not in label and "gender" in ((await btn.get_attribute("aria-label") or "").lower()):
                    label = label + " " + (await btn.get_attribute("aria-label") or "").lower()
                kws = self._pick_keywords_for_dropdown(label)
                await btn.click(timeout=3000)
                await asyncio.sleep(0.7)
                options = page.locator("[role='option']:visible, ul[role='listbox'] li:visible")
                ocnt = await options.count()
                picked = False
                import re as _re
                for kw in kws:
                    kw_pat = _re.compile(r"\b" + _re.escape(kw) + r"\b", _re.I)
                    for oi in range(ocnt):
                        opt = options.nth(oi)
                        otxt = (await opt.inner_text()).strip().lower()
                        if otxt == kw or kw_pat.search(otxt):
                            await opt.click(timeout=3000)
                            picked = True
                            break
                    if picked:
                        break
                if not picked and ocnt > 0:
                    for oi in range(ocnt):
                        opt = options.nth(oi)
                        otxt = (await opt.inner_text()).strip().lower()
                        if "sélectionnez" not in otxt and "select" not in otxt:
                            await opt.click(timeout=3000)
                            break
                await asyncio.sleep(0.3)
            except Exception:
                try:
                    await page.keyboard.press("Escape")
                except Exception:
                    pass

        # 1b. Empty searchable multi-select prompt fields ("0 items selected") inside formField-*
        prompt_fields = page.locator("[data-automation-id^='formField-']")
        p_cnt = await prompt_fields.count()
        for pi in range(p_cnt):
            ff = prompt_fields.nth(pi)
            try:
                aid = await ff.get_attribute("data-automation-id") or ""
                if await ff.locator("[data-automation-id='selectedItemList']").count() == 0:
                    continue
                if await ff.locator("[data-automation-id='selectedItemList'] li").count() > 0:
                    continue
                if await ff.locator("input:visible").count() == 0:
                    continue
                ff_txt = (await ff.inner_text()).lower()
                if any(k in ff_txt or k in aid.lower() for k in ("gender", "genre", "sexe")):
                    queries = ["Male", "Man", "Homme", "Prefer not", "I do not"]
                else:
                    queries = self._pick_keywords_for_dropdown(ff_txt)
                await self._fill_prompt_search(
                    page,
                    aid,
                    f"[data-automation-id='{aid}'] input:visible",
                    queries,
                )
            except Exception:
                pass

        # 2. Radio button groups inside formFields
        fields = page.locator("[data-automation-id^='formField']")
        fcount = await fields.count()
        for fi in range(fcount):
            ff = fields.nth(fi)
            try:
                radios = ff.locator("input[type='radio']")
                rcnt = await radios.count()
                if rcnt == 0:
                    continue
                already_checked = any([await radios.nth(ri).is_checked() for ri in range(rcnt)])
                if already_checked:
                    continue
                ff_txt = (await ff.inner_text()).lower()
                want = self._pick_yes_or_no_for_question(ff_txt)
                want_tokens = ("non", "no", "false") if want == "no" else ("oui", "yes", "true")
                chosen = None
                for ri in range(rcnt):
                    r = radios.nth(ri)
                    val = (await r.get_attribute("value") or "").lower()
                    lbl = await self._get_field_label(r)
                    if any(tok in val or tok in lbl for tok in want_tokens):
                        chosen = r
                        break
                if chosen is None:
                    chosen = radios.first
                await chosen.check(force=True)
            except Exception:
                pass

        # 3. Textareas (motivation / cover letter / open questions)
        textareas = page.locator("textarea:visible")
        tcnt = await textareas.count()
        for ti in range(tcnt):
            ta = textareas.nth(ti)
            try:
                if (await ta.input_value()).strip():
                    continue
                lbl = await self._get_field_label(ta)
                if cover_letter_text and any(k in lbl for k in ("motivation", "lettre", "cover", "commentaire", "pourquoi", "pourquoi", "why")):
                    await ta.fill(cover_letter_text[:3000])
                elif cover_letter_text:
                    await ta.fill(cover_letter_text[:2000])
                else:
                    await ta.fill(
                        "Senior Full-Stack & AI Engineer (6+ yrs prod: Python/FastAPI/NestJS, TypeScript/React/Next.js, LLMs). "
                        "Part-time immediately; full-time (CDI) from April 2027."
                    )
            except Exception:
                pass

        # 4. Unfilled text/number inputs inside formFields
        inputs = page.locator("input[type='text']:visible, input[type='number']:visible")
        icnt = await inputs.count()
        for ii in range(icnt):
            inp = inputs.nth(ii)
            try:
                aid = (await inp.get_attribute("data-automation-id") or "").lower()
                nm = (await inp.get_attribute("name") or "").lower()
                if aid == "beecatcher" or nm == "website":
                    continue
                if (await inp.input_value()).strip():
                    continue
                lbl = await self._get_field_label(inp)
                ph = (await inp.get_attribute("placeholder") or "").lower()
                if "date" in lbl or "disponib" in lbl or "yyyy" in ph or "aaaa" in ph:
                    if "dd" in ph or "jj" in ph:
                        await inp.fill("01/04/2027")
                    else:
                        await inp.fill("2027-04-01")
                elif "linkedin" in lbl:
                    await inp.fill(self.candidate.get("linkedin", "https://www.linkedin.com/in/xvimnt"))
                elif "github" in lbl or "portfolio" in lbl or "site" in lbl:
                    await inp.fill(self.candidate.get("github", "https://github.com/xvimnt"))
                elif "salaire" in lbl or "salary" in lbl or "rémunération" in lbl or "gratification" in lbl:
                    await inp.fill("65000")
                elif "ville" in lbl or "city" in lbl:
                    await inp.fill(self.candidate.get("city", "Courbevoie"))
                elif "école" in lbl or "school" in lbl or "établissement" in lbl:
                    await inp.fill(self.candidate.get("school", "ECE OMNES"))
                elif "durée" in lbl or "duration" in lbl:
                    await inp.fill("CDI / Full-time")
                elif any(k in lbl for k in ("year", "expérience", "experience", "année")):
                    await inp.fill("6")
            except Exception:
                pass

        # 5. Date section segmented inputs (DD/MM/YYYY) if empty & required
        try:
            day_inps = page.locator("input[data-automation-id='dateSectionDay-input']:visible")
            mon_inps = page.locator("input[data-automation-id='dateSectionMonth-input']:visible")
            yr_inps = page.locator("input[data-automation-id='dateSectionYear-input']:visible")
            for idx in range(min(await day_inps.count(), await mon_inps.count(), await yr_inps.count())):
                if not (await yr_inps.nth(idx).input_value()).strip():
                    await day_inps.nth(idx).fill("01")
                    await mon_inps.nth(idx).fill("04")
                    await yr_inps.nth(idx).fill("2027")
        except Exception:
            pass

        # 6. Required / consent / agreement checkboxes
        cb_selectors = (
            "[data-automation-id='agreementCheckbox'] input[type='checkbox'], "
            "input[data-automation-id='agreementCheckbox'], "
            "input[type='checkbox'][aria-required='true']"
        )
        cbs = page.locator(cb_selectors)
        for ci in range(await cbs.count()):
            try:
                cb = cbs.nth(ci)
                if not await cb.is_checked():
                    await cb.check(force=True)
            except Exception:
                pass

        # Also check consent checkboxes whose label matches consent/terms/privacy
        all_cbs = page.locator("input[type='checkbox']")
        for ci in range(await all_cbs.count()):
            try:
                cb = all_cbs.nth(ci)
                if await cb.is_checked():
                    continue
                lbl = await self._get_field_label(cb)
                if any(k in lbl for k in ("j'accepte", "accepte", "consent", "agree", "terms", "privacy", "conditions", "confidentialité")):
                    await cb.check(force=True)
            except Exception:
                pass

    async def _collect_errors(self, page: Page) -> str:
        try:
            msgs = await page.locator(
                "[data-automation-id='errorMessage']:visible, "
                "[data-automation-id='validationErrorMessage']:visible, "
                "[data-automation-id='errorHeading']:visible, "
                "[data-automation-id='errorBanner']:visible, "
                "[role='alert']:visible"
            ).all_inner_texts()
            clean = [m.strip() for m in msgs if m.strip() and "successfully uploaded" not in m.lower()]
            return " | ".join(clean[:5])
        except Exception:
            return ""

    async def _wait_loading(self, page: Page, timeout_ms: int = 10000):
        try:
            spinner = page.locator("[data-automation-id='wd-LoadingPanel']:visible").first
            if await spinner.count() > 0:
                await spinner.wait_for(state="hidden", timeout=timeout_ms)
        except Exception:
            pass

    async def _verify_applied_on_job_page(self, page: Page, original_url: str) -> bool:
        """If redirected to /application after Submit without explicit text yet, verify via job page badge."""
        try:
            clean_job_url = original_url.split("/apply")[0]
            await page.goto(clean_job_url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)
            await self._wait_loading(page, 6000)
            body = (await page.locator("body").inner_text()).lower()
            return any(m in body for m in ALREADY_APPLIED_MARKERS)
        except Exception:
            return False

    async def _get_step_label(self, page: Page) -> str:
        try:
            active = page.locator("[data-automation-id='progressBarActiveStep']").first
            if await active.count() > 0:
                return (await active.inner_text()).strip().replace("\n", " ")
        except Exception:
            pass
        return page.url.split("/")[-1]

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        domain = urllib.parse.urlparse(url).netloc.lower()
        print(f"[{self.ats_name}] Loading Workday URL: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(3.5)
            await self._wait_loading(page, 8000)
            await asyncio.sleep(1.0)
            await self._dismiss_cookies(page)

            # Follow external corporate wrapper link (e.g. hitachirail.com -> hitachi.wd1.myworkdayjobs.com)
            if "myworkdayjobs.com" not in page.url.lower():
                wd_link = page.locator("a[href*='myworkdayjobs.com']:visible").first
                if await wd_link.count() > 0:
                    wd_href = await wd_link.get_attribute("href")
                    if wd_href:
                        wd_full = urllib.parse.urljoin(page.url, wd_href)
                        print(f"[{self.ats_name}] Following Workday redirect link: {wd_full}", flush=True)
                        await page.goto(wd_full, wait_until="domcontentloaded", timeout=40000)
                        await asyncio.sleep(3.5)
                        await self._wait_loading(page, 8000)
                        await self._dismiss_cookies(page)
                        domain = urllib.parse.urlparse(page.url).netloc.lower()

            if await self._has_captcha(page):
                return False, f"Workday CAPTCHA detected on {domain}"

            body_lower = (await page.locator("body").inner_text()).lower()
            err_banner = await self._collect_errors(page)
            if any(m in body_lower or m in err_banner.lower() for m in CLOSED_MARKERS):
                return False, "MyWorkdayJobs job closed"

            if any(m in body_lower for m in ALREADY_APPLIED_MARKERS):
                return True, f"Already applied on MyWorkdayJobs ({page.url})"

            # Click Apply / Continue Application if still on the posting landing page
            if "/apply" not in page.url.lower():
                apply_btn = page.locator(self.APPLY_OR_CONTINUE_SELECTOR).first
                if await apply_btn.count() > 0 and await apply_btn.is_visible():
                    btn_txt = (await apply_btn.inner_text()).strip().lower()
                    if any(m in btn_txt for m in ALREADY_APPLIED_MARKERS):
                        return True, f"Already applied on MyWorkdayJobs ({page.url})"
                    btn_href = await apply_btn.get_attribute("href")
                    await apply_btn.click(timeout=10000)
                    await asyncio.sleep(3.0)
                    await self._wait_loading(page, 6000)
                    if "/apply" not in page.url.lower() and btn_href:
                        full_href = urllib.parse.urljoin(page.url, btn_href)
                        await page.goto(full_href, wait_until="domcontentloaded", timeout=30000)
                        await asyncio.sleep(3.0)
                        await self._wait_loading(page, 6000)

            # Handle modal choice: prefer useMyLastApplication over applyManually
            for opt_sel in (
                "[data-automation-id='useMyLastApplication']",
                "[data-automation-id='applyManually']",
            ):
                opt = page.locator(opt_sel).first
                try:
                    if await opt.count() > 0 and await opt.is_visible() and await opt.is_enabled():
                        await opt.click(timeout=8000)
                        await asyncio.sleep(4)
                        break
                except Exception:
                    pass

            if await self._has_captcha(page):
                return False, f"Workday CAPTCHA detected on {domain}"
            if await self._is_login_wall(page):
                auth_ok, auth_msg = await self._auto_authenticate(page, domain)
                if not auth_ok:
                    return False, auth_msg
                await asyncio.sleep(3.0)
                await self._wait_loading(page, 8000)
                body_post_auth = (await page.locator("body").inner_text()).lower()
                if any(m in body_post_auth for m in CLOSED_MARKERS):
                    return False, "MyWorkdayJobs job closed"
                if any(m in body_post_auth for m in ALREADY_APPLIED_MARKERS):
                    return True, f"Already applied on MyWorkdayJobs ({page.url})"
                if "/apply" not in page.url.lower() and await page.locator("[data-automation-id='progressBarActiveStep']").count() == 0:
                    apply_btn = page.locator(self.APPLY_OR_CONTINUE_SELECTOR).first
                    if await apply_btn.count() > 0 and await apply_btn.is_visible():
                        btn_txt = (await apply_btn.inner_text()).strip().lower()
                        if any(m in btn_txt for m in ALREADY_APPLIED_MARKERS):
                            return True, f"Already applied on MyWorkdayJobs ({page.url})"
                        await apply_btn.click(timeout=10000)
                        await asyncio.sleep(3.0)
                        await self._wait_loading(page, 6000)
                    for opt_sel in (
                        "[data-automation-id='useMyLastApplication']",
                        "[data-automation-id='applyManually']",
                    ):
                        opt = page.locator(opt_sel).first
                        try:
                            if await opt.count() > 0 and await opt.is_visible() and await opt.is_enabled():
                                await opt.click(timeout=8000)
                                await asyncio.sleep(4)
                                break
                        except Exception:
                            pass

            prev_step = ""
            stuck_count = 0

            for step_idx in range(1, 11):
                await asyncio.sleep(1.5)
                if await self._has_captcha(page):
                    return False, f"Workday CAPTCHA detected on {domain}"
                if await self._is_login_wall(page):
                    auth_ok, auth_msg = await self._auto_authenticate(page, domain)
                    if not auth_ok:
                        return False, auth_msg
                    await asyncio.sleep(3.0)
                    await self._wait_loading(page, 8000)

                body_lower = (await page.locator("body").inner_text()).lower()
                if await self._check_confirmation(page, body_lower):
                    return True, f"Confirmed MyWorkdayJobs submission ({page.url})"

                step_label = await self._get_step_label(page)
                step_lower = step_label.lower()
                cur_url_lower = page.url.lower()
                print(f"[{self.ats_name}] Step {step_idx}: {step_label}", flush=True)

                if (
                    await page.locator("[data-automation-id='applyFlowMyInfoPage']").count() > 0
                    or any(k in step_lower for k in ("mes données personnelles", "my information"))
                    or "/apply/applymanually" in cur_url_lower and "step 1" in step_lower
                ):
                    await self._fill_my_info_step(page)
                elif (
                    await page.locator("[data-automation-id='applyFlowMyExperiencePage'], [data-automation-id='applyFlowMyExpPage']").count() > 0
                    or any(k in step_lower for k in ("mon expérience", "my experience"))
                ):
                    await self._fill_my_experience_step(page)
                    await self._fill_questions_and_disclosures(page, cover_letter_text)
                else:
                    # Application Questions, Voluntary Disclosures, Self-Identify, or Review
                    await self._fill_questions_and_disclosures(page, cover_letter_text)

                next_btn = page.locator(
                    "[data-automation-id='pageFooterNextButton']:visible, "
                    "button:has-text('Soumettre'):visible, button:has-text('Submit'):visible"
                ).first
                try:
                    await self._wait_loading(page, 8000)
                    await next_btn.wait_for(state="visible", timeout=10000)
                except Exception:
                    pass

                if await next_btn.count() == 0:
                    # Double check confirmation if no footer button remains (or redirected to /application)
                    await self._wait_loading(page, 8000)
                    body_lower = (await page.locator("body").inner_text()).lower()
                    if await self._check_confirmation(page, body_lower):
                        return True, f"Confirmed MyWorkdayJobs submission ({page.url})"
                    path_lower = urllib.parse.urlparse(page.url).path.lower()
                    if path_lower.endswith("/application") or "/application?" in page.url.lower():
                        if await self._verify_applied_on_job_page(page, url):
                            return True, f"Confirmed MyWorkdayJobs submission via job page ({page.url})"
                    err_txt = await self._collect_errors(page)
                    return False, f"No Next/Submit button found on step '{step_label}': {err_txt}"

                btn_label = (await next_btn.inner_text()).strip().lower()
                is_submit_click = any(k in btn_label for k in ("soumettre", "submit"))
                await next_btn.scroll_into_view_if_needed()
                if not await next_btn.is_enabled():
                    await asyncio.sleep(3.0)
                    await self._wait_loading(page, 8000)
                    body_check = (await page.locator("body").inner_text()).lower()
                    if await self._check_confirmation(page, body_check):
                        return True, f"Confirmed MyWorkdayJobs submission ({page.url})"
                await next_btn.click(timeout=10000)
                await asyncio.sleep(5 if is_submit_click else 4)
                await self._wait_loading(page, 10000)

                if is_submit_click:
                    for _ in range(5):
                        body_after = (await page.locator("body").inner_text()).lower()
                        if await self._check_confirmation(page, body_after):
                            return True, f"Confirmed MyWorkdayJobs submission ({page.url})"
                        await asyncio.sleep(1.5)
                        await self._wait_loading(page, 5000)

                body_after = (await page.locator("body").inner_text()).lower()
                if await self._check_confirmation(page, body_after):
                    return True, f"Confirmed MyWorkdayJobs submission ({page.url})"
                path_after = urllib.parse.urlparse(page.url).path.lower()
                if is_submit_click and (path_after.endswith("/application") or "/apply" not in path_after):
                    if await self._verify_applied_on_job_page(page, url):
                        return True, f"Confirmed MyWorkdayJobs submission via job page ({page.url})"

                new_step = await self._get_step_label(page)
                if new_step == prev_step or new_step == step_label:
                    err_txt = await self._collect_errors(page)
                    if err_txt or new_step == step_label:
                        stuck_count += 1
                        print(f"[{self.ats_name}] Step '{step_label}' did not advance (stuck={stuck_count}): {err_txt}", flush=True)
                        if stuck_count >= 2:
                            return False, f"Workday blocked on step '{step_label}': {err_txt or 'step unchanged'}"
                        prev_step = new_step
                        continue
                stuck_count = 0
                prev_step = new_step

            return False, f"Workday exceeded max 10 steps without confirmation ({page.url})"

        except Exception as e:
            return False, f"MyWorkdayJobs error: {e}"
