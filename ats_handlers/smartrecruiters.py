"""
SmartRecruiters candidate portal handler.
Detects DataDome / Cloudflare Captcha on oneclick-ui.
If blocked by captcha, marks as 'captcha_detected' with 1-click apply URL recorded
so user or persistent session can complete it cleanly without false positive.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler

class SmartRecruitersHandler(BaseATSHandler):
    ats_name = "SmartRecruiters"
    domains = ["jobs.smartrecruiters.com", "smartrecruiters.com", "smartr.me"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains) or "smartrecruiters" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}")

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await asyncio.sleep(2)

            # Accept cookies
            try:
                accept_btn = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter')").first
                if await accept_btn.count() > 0:
                    await accept_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # Check early for DataDome / CAPTCHA challenge (e.g. ?oga=true landing directly on interstitial)
            content_init = await page.content()
            has_captcha_init = await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0
            if "geo.captcha-delivery.com" in page.url or "geo.captcha-delivery.com" in content_init or has_captcha_init:
                print(f"[{self.ats_name}] DataDome captcha challenge detected.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {page.url}"

            # Find apply link only if not already on oneclick-ui form
            target_url = page.url if "/oneclick-ui/" in page.url.lower() else None
            if "/oneclick-ui/" not in page.url.lower():
                apply_btn = page.locator(
                    "a#st-apply, a[href*='oneclick-ui'], "
                    "a:has-text('Je suis intéressé'), button:has-text('Je suis intéressé'), "
                    "a:has-text(\"I'm interested\"), button:has-text(\"I'm interested\")"
                ).first
                try:
                    await apply_btn.wait_for(state="attached", timeout=6000)
                except Exception:
                    pass
                if await apply_btn.count() == 0:
                    return False, "Apply button not found on SmartRecruiters landing page"

                target_url = await apply_btn.get_attribute("href")
                await apply_btn.click()
                await asyncio.sleep(5)

            # Check if an actual DataDome / CAPTCHA challenge intercepted (do not false-positive on telemetry scripts)
            content = await page.content()
            has_captcha_iframe = await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0
            if "geo.captcha-delivery.com" in page.url or "geo.captcha-delivery.com" in content or has_captcha_iframe:
                print(f"[{self.ats_name}] DataDome captcha challenge detected on oneclick-ui form.")
                return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

            # SmartRecruiters oneclick-ui renders fields inside Shadow DOM web components (spl-input, spl-dropzone)
            for step in range(3):
                # Upload CV to spl-dropzone (skipping profile photo file input)
                if step == 0 and self.cv_path.exists():
                    cv_inp = page.locator("spl-dropzone input[type='file'], oc-resume-upload input[type='file']").first
                    if await cv_inp.count() == 0:
                        for f_inp in await page.locator("input[type='file']").all():
                            accept = (await f_inp.get_attribute("accept") or "").lower()
                            if "image" not in accept:
                                cv_inp = f_inp
                                break
                    if await cv_inp.count() > 0:
                        await cv_inp.set_input_files(str(self.cv_path))
                        await asyncio.sleep(2.5)

                field_map = [
                    ("#first-name-input input, input[name*='first_name'], input[id*='first-name']", self.candidate["first_name"]),
                    ("#last-name-input input, input[name*='last_name'], input[id*='last-name']", self.candidate["last_name"]),
                    ("#email-input input, input[name='email'], input[type='email']", self.candidate["email"]),
                    ("#confirm-email-input input", self.candidate["email"]),
                    ("#phone-number-input input, spl-phone-field input, input[type='tel']", self.candidate["phone"]),
                    ("#location-input input, spl-autocomplete input", f"{self.candidate['city']}, {self.candidate['country']}"),
                ]
                for sel, val in field_map:
                    try:
                        loc = page.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            cur = await loc.input_value()
                            if not cur or not cur.strip():
                                await loc.fill(val)
                                if "location" in sel or "autocomplete" in sel:
                                    await asyncio.sleep(1)
                                    opt = page.locator("[role='option']:visible, spl-menu-item:visible").first
                                    if await opt.count() > 0:
                                        await opt.click()
                    except Exception:
                        pass

                # Handle Establishment / Établissement / School / University fields (choose ECE, Paris)
                try:
                    est_locs = [
                        page.locator("spl-autocomplete[label*='Établissement' i] input:visible, spl-autocomplete[label*='Establishment' i] input:visible, spl-autocomplete[label*='School' i] input:visible"),
                        page.locator("spl-autocomplete:has-text('Établissement') input:visible, spl-autocomplete:has-text('Establishment') input:visible"),
                    ]
                    filled_est = False
                    for grp in est_locs:
                        for i in range(await grp.count()):
                            el = grp.nth(i)
                            if not (await el.input_value()).strip():
                                await el.click()
                                await el.fill("ECE, Paris")
                                await asyncio.sleep(1.2)
                                opt = page.locator("[role='option']:has-text('ECE'):visible, spl-menu-item:has-text('ECE'):visible, li:has-text('ECE'):visible").first
                                if await opt.count() > 0:
                                    await opt.click()
                                    await asyncio.sleep(0.5)
                                filled_est = True
                    if not filled_est:
                        est_inps = page.locator("spl-autocomplete input:visible, input[id*='school' i]:visible, input[id*='etablissement' i]:visible, input[id*='establishment' i]:visible, input[type='text']:visible")
                        for i in range(await est_inps.count()):
                            el = est_inps.nth(i)
                            if (await el.input_value()).strip():
                                continue
                            lbl = await el.evaluate("e => (e.closest('spl-autocomplete, spl-form-field, div, label')?.getAttribute('label') || e.closest('spl-form-field, div, label')?.innerText || e.getAttribute('aria-label') || e.placeholder || '').toLowerCase()")
                            if any(k in lbl for k in ("establishment", "établissement", "etablissement", "school", "école", "ecole", "university", "université")):
                                await el.fill("ECE, Paris")
                                await asyncio.sleep(1.2)
                                opt = page.locator("[role='option']:has-text('ECE'):visible, spl-menu-item:has-text('ECE'):visible, li:has-text('ECE'):visible").first
                                if await opt.count() > 0:
                                    await opt.click()
                                    await asyncio.sleep(0.5)
                except Exception:
                    pass

                if cover_letter_text:
                    try:
                        cl_box = page.locator("textarea:visible").first
                        if await cl_box.count() > 0 and not (await cl_box.input_value()).strip():
                            await cl_box.fill(cover_letter_text)
                    except Exception:
                        pass

                # Fill any remaining empty required text inputs cleanly (NEVER dump hardcoded internship text!)
                try:
                    req_inps = page.locator("input[required]:visible, spl-input[required] input:visible")
                    for ri in range(await req_inps.count()):
                        el = req_inps.nth(ri)
                        itype = (await el.get_attribute("type") or "text").lower()
                        if itype in ("checkbox", "radio", "file", "hidden"):
                            continue
                        if not (await el.input_value()).strip():
                            lbl = await el.evaluate("e => (e.closest('spl-form-field, spl-input, div, label')?.getAttribute('label') || e.closest('spl-form-field, div, label')?.innerText || e.getAttribute('aria-label') || e.placeholder || '').toLowerCase()")
                            if "linkedin" in lbl:
                                await el.fill("https://www.linkedin.com/in/xvimnt")
                            elif "github" in lbl or "portfolio" in lbl or "website" in lbl:
                                await el.fill("https://github.com/xvimnt")
                            elif "city" in lbl or "ville" in lbl:
                                await el.fill(self.candidate["city"])
                            elif any(k in lbl for k in ("salary", "salaire", "salarial", "prétention", "pretention", "compensation", "rémun")):
                                await el.fill("54,000 - 62,000 EUR/year (58k-68k for AI/LLM roles, open to discuss)")
                            elif any(k in lbl for k in ("start", "disponib", "notice", "préavis", "when")):
                                await el.fill("Part-time immediately; full-time (CDI) from April 2027")
                            else:
                                print(f"  [{self.ats_name}] Skipping unmatched required field: {lbl[:80]!r}", flush=True)

                    cbs = page.locator("spl-checkbox input[type='checkbox'], input[type='checkbox']:visible")
                    for ci in range(await cbs.count()):
                        cb = cbs.nth(ci)
                        if not await cb.is_checked():
                            try:
                                await cb.check(force=True)
                            except Exception:
                                pass
                except Exception:
                    pass

                # Remove any empty/duplicate Education ("Enseignement") entry added by CV parser before clicking Next
                try:
                    edu_cards = page.locator("oc-education-form, [data-test*='education'], section:has-text('Enseignement') spl-card, section:has-text('Education') spl-card")
                    if await edu_cards.count() > 1:
                        for idx in range(await edu_cards.count() - 1, 0, -1):
                            card = edu_cards.nth(idx)
                            inps = card.locator("input[type='text']:visible")
                            vals = [((await inps.nth(k).input_value()) or "").strip() for k in range(await inps.count())]
                            if all(not v for v in vals):
                                del_btn = card.locator("button:has-text('Supprimer'), button:has-text('Delete'), spl-button:has-text('Supprimer'), spl-button:has-text('Delete'), button[aria-label*='delete' i], button[aria-label*='supprimer' i]").first
                                if await del_btn.count() > 0:
                                    await del_btn.click()
                                    await asyncio.sleep(0.5)
                                    print(f"  [{self.ats_name}] Removed empty extra education block #{idx + 1}", flush=True)
                except Exception:
                    pass

                await asyncio.sleep(1)

                # Re-check for CAPTCHA challenge before clicking Next / Submit
                if await page.locator("iframe[src*='captcha-delivery']:visible").count() > 0 or "geo.captcha-delivery.com" in page.url:
                    return False, f"DataDome Captcha detected. Direct Apply URL: {target_url or page.url}"

                submit_btn = page.locator(
                    "spl-button:has-text('Envoyer'):visible, button:has-text('Envoyer'):visible, "
                    "spl-button:has-text('Submit'):visible, button[type='submit']:has-text('Submit'):visible"
                ).first
                if await submit_btn.count() > 0:
                    await submit_btn.scroll_into_view_if_needed()
                    await submit_btn.click()
                    await asyncio.sleep(6)
                    body = (await page.inner_text("body")).lower()
                    if any(k in body for k in ["merci", "thank you", "candidature a bien été", "application submitted", "successfully submitted"]):
                        return True, "Application Submitted & Confirmed on SmartRecruiters"
                    try:
                        errs = await page.locator("spl-error-message:visible, [role='alert']:visible").all_inner_texts()
                        errs = [e.strip() for e in errs if e.strip()]
                        if errs:
                            print(f"[{self.ats_name}] Validation errors: {errs[:5]}", flush=True)
                    except Exception:
                        pass
                    break

                next_btn = page.locator(
                    "spl-button:has-text('Suivant'):visible, button:has-text('Suivant'):visible, "
                    "spl-button:has-text('Next'):visible, button:has-text('Next'):visible"
                ).first
                if await next_btn.count() > 0:
                    await next_btn.scroll_into_view_if_needed()
                    await next_btn.click()
                    await asyncio.sleep(3)
                    continue
                break

            return False, f"SmartRecruiters form could not be submitted automatically (URL: {page.url})"

        except Exception as e:
            print(f"[{self.ats_name}] Error: {e}")
            return False, str(e)
