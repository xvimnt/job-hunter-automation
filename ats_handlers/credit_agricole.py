import asyncio, os, re
import urllib.parse
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")
CL_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Credit_Agricole_Cover_Letter.pdf")

async def apply_credit_agricole(page, apply_url):
    print(f"\n[Crédit Agricole ATS] Navigating to: {apply_url}")
    await page.goto(apply_url, wait_until="networkidle", timeout=45000)
    await asyncio.sleep(2)

    # Cookie banner if present
    try:
        accept = page.locator("button.rgpd-btn-accept, button:has-text('ACCEPTER')").first
        if await accept.count() > 0 and await accept.is_visible():
            await accept.click()
            await asyncio.sleep(1)
    except Exception:
        pass

    # If redirected to an offer page (/fr/nos-offres-emploi/...), locate and follow candidature-invite
    if "candidature-invite" not in page.url:
        try:
            invite_link = page.locator("a[href*='candidature-invite']").first
            if await invite_link.count() == 0:
                postuler = page.locator("button:has-text('Je postule'), a:has-text('Je postule'), button:has-text('Postuler'), a:has-text('Postuler')").first
                if await postuler.count() > 0 and await postuler.is_visible():
                    await postuler.click()
                    await asyncio.sleep(2)
            invite_link = page.locator("a[href*='candidature-invite']").first
            if await invite_link.count() > 0:
                href = await invite_link.get_attribute("href")
                if href:
                    target_url = urllib.parse.urljoin(page.url, href)
                    print(f"[Crédit Agricole ATS] Following guest apply URL: {target_url}")
                    await page.goto(target_url, wait_until="networkidle", timeout=45000)
                    await asyncio.sleep(2)
        except Exception as e:
            print("[CA] Guest link lookup warn:", e)

    # Cookie banner if present on guest apply page
    try:
        accept = page.locator("button.rgpd-btn-accept, button:has-text('ACCEPTER')").first
        if await accept.count() > 0 and await accept.is_visible():
            await accept.click()
            await asyncio.sleep(1)
    except Exception:
        pass

    # Civility: open custom .summary dropdown if visible and pick Monsieur (*-1020)
    try:
        summary = page.locator(".summary:has-text('civilité'), .summary:has-text('Civilité')").first
        if await summary.count() > 0 and await summary.is_visible():
            await summary.click()
            await asyncio.sleep(0.5)
            lbl_m = page.locator("label[for$='-1020']:visible, li:has-text('Monsieur'):visible").first
            if await lbl_m.count() > 0 and await lbl_m.is_visible():
                await lbl_m.click()
                await asyncio.sleep(0.4)
        await page.evaluate("""() => {
            const rad = document.querySelector("input[name='apply_civility'][value='1020']") ||
                        document.querySelector("input[name='apply_civility'][value='1']");
            if (rad && !rad.checked) {
                rad.checked = true;
                rad.click();
                rad.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const sum = document.querySelector(".summary");
            if (sum && sum.innerText.toLowerCase().includes("civilité")) {
                sum.innerText = "Monsieur";
            }
        }""")
    except Exception as e:
        print("[CA] Civility warn:", e)

    # Name fields
    await page.locator("#apply_firstname").fill("Javier")
    await page.locator("#apply_lastname").fill("Monterroso")
    await page.locator("#apply_email").fill("jvmonteros98@gmail.com")
    await page.locator("#apply_phone").fill("0753425809")

    # Upload CV & wait for .input-container.upload.cv data-url
    print("[CA] Uploading CV...")
    await page.locator("#apply_cv_name").set_input_files(str(CV_PATH))
    for _ in range(12):
        data_url = await page.locator(".input-container.upload.cv").first.get_attribute("data-url")
        if data_url:
            break
        await asyncio.sleep(1)

    # Upload Cover Letter (fallback to CV_PATH if Credit_Agricole_Cover_Letter.pdf is absent) & wait for .input-container.upload.lm data-url
    cl_file = CL_PATH if CL_PATH.exists() else CV_PATH
    print(f"[CA] Uploading Cover Letter ({cl_file.name})...")
    await page.locator("#apply_motivation_name").set_input_files(str(cl_file))
    for _ in range(12):
        data_url = await page.locator(".input-container.upload.lm").first.get_attribute("data-url")
        if data_url:
            break
        await asyncio.sleep(1)

    # Check conditions if present on the form
    print("[CA] Checking conditions...")
    try:
        lbl = page.locator("label[for='form-apply-conditions']").first
        if await lbl.count() > 0 and await lbl.is_visible():
            await lbl.scroll_into_view_if_needed()
            await lbl.click()
        else:
            cond = page.locator("input#form-apply-conditions").first
            if await cond.count() > 0:
                await cond.check(force=True)
        # Also check any visible required consent checkbox inside the application form
        form_cbs = page.locator("#applyBtn").locator("xpath=ancestor::form").locator("input[type='checkbox'][required]:visible")
        for ci in range(await form_cbs.count()):
            cb = form_cbs.nth(ci)
            if not await cb.is_checked():
                await cb.check(force=True)
    except Exception as e:
        print("[CA] Conditions warn:", e)

    await asyncio.sleep(1)

    # Submit using #applyBtn and capture POST/XHR status for transparent diagnosis
    print("[CA] Submitting application...")
    xhr_logs = []
    async def _on_resp(resp):
        try:
            if resp.request.method == "POST" and "groupecreditagricole.jobs" in resp.url:
                txt = (await resp.text())[:300]
                xhr_logs.append(f"HTTP {resp.status} {resp.url}: {txt}")
        except Exception:
            pass

    page.on("response", _on_resp)
    try:
        btn = page.locator("#applyBtn").first
        await btn.click()

        for _ in range(15):
            await asyncio.sleep(1)
            body = (await page.inner_text("body")).lower()
            if "merci" in body or "confirm" in body or "transmise" in body or "enregistrée" in body or "merci" in page.url or "candidature-confirmation" in page.url:
                break
    finally:
        try:
            page.remove_listener("response", _on_resp)
        except Exception:
            pass

    body_text = await page.inner_text("body")
    xhr_joined = " ".join(xhr_logs).lower()
    is_success = (
        any(w in body_text.lower() for w in ["merci", "bien été prise en compte", "transmise", "enregistrée", "remercie", "déjà postulé", "deja postule"])
        or "déjà postulé" in xhr_joined
        or "d\\u00e9j\\u00e0 postul\\u00e9" in xhr_joined
        or "confirmation" in page.url
    )
    if not is_success:
        if xhr_logs:
            print(f"[CA] POST response: {xhr_logs[-1]}", flush=True)
        try:
            errs = await page.locator(".error:visible, .invalid-feedback:visible, [class*='error']:visible").all_inner_texts()
            errs = [e.strip() for e in errs if e.strip()]
            if errs:
                print(f"[CA] Validation errors: {errs[:5]}")
        except Exception:
            pass
    print(f"[CA] Result: is_success={is_success}, final_url={page.url}")
    return is_success, page.url

from ats_handlers.base_handler import BaseATSHandler

class CreditAgricoleHandler(BaseATSHandler):
    ats_name = "CreditAgricole"
    domains = ["groupecreditagricole.jobs", "creditagricole.jobs"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains)

    async def apply(self, page, job, cover_letter_text: str):
        url = job.get("apply_url") or job.get("url")
        ok, res_url = await apply_credit_agricole(page, url)
        return ok, f"Crédit Agricole submitted: {res_url}"

