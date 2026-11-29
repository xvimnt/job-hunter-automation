import asyncio, os, re
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")

async def apply_gestmax(page, apply_url, cover_letter_pdf):
    print(f"\n[Gestmax ATS] Navigating to: {apply_url}")
    await page.goto(apply_url, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(2.5)

    # If redirected to the job description page (not yet on /apply/ or /cv/upload/), click POSTULER
    file_inputs = await page.locator("input[type='file']").all()
    if len(file_inputs) < 2:
        postuler_link = page.locator("a:has-text('POSTULER'), a:has-text('Postuler'), a[href*='/apply/']").first
        if await postuler_link.count() > 0:
            href = await postuler_link.get_attribute("href")
            if href:
                print(f"[Gestmax] Following POSTULER link -> {href}")
                await page.goto(href, wait_until="domcontentloaded", timeout=45000)
                await asyncio.sleep(2.5)
            else:
                await postuler_link.click()
                await asyncio.sleep(3)
        file_inputs = await page.locator("input[type='file']").all()

    # Step 1: Upload CV and Cover Letter
    if len(file_inputs) >= 2:
        print("[Gestmax] Uploading CV...")
        await file_inputs[0].set_input_files(str(CV_PATH))
        await asyncio.sleep(2)
        print("[Gestmax] Uploading Cover Letter...")
        await file_inputs[1].set_input_files(str(cover_letter_pdf))
        await asyncio.sleep(2)
        
        # Click Suivant to parse and move to Step 2
        print("[Gestmax] Submitting step 1 to reach Step 2...")
        await page.locator("#submit").first.click()
        await page.wait_for_load_state("domcontentloaded")
        await asyncio.sleep(3.5)

    print(f"[Gestmax] Step 2 URL: {page.url}")

    # Fill mandatory fields
    # candidate_email2 (confirm email)
    if await page.locator("#candidate_email2").count() > 0:
        await page.locator("#candidate_email2").fill("jvmonteros98@gmail.com")

    # candidate_password & password2 (create account password for candidate portal)
    pwd = "MbdaPassword2026!"
    if await page.locator("#candidate_password").count() > 0:
        await page.locator("#candidate_password").fill(pwd)
    if await page.locator("#candidate_password2").count() > 0:
        await page.locator("#candidate_password2").fill(pwd)

    # Gender (M.)
    if await page.locator("#cand_gender").count() > 0:
        await page.locator("#cand_gender").select_option(value="001")

    # Names
    if await page.locator("#candidate_first_name").count() > 0:
        await page.locator("#candidate_first_name").fill("Javier")
    if await page.locator("#candidate_last_name").count() > 0:
        await page.locator("#candidate_last_name").fill("Monterroso")

    # Address / Zip / Town
    if await page.locator("#candidate_zip").count() > 0:
        await page.locator("#candidate_zip").fill("75001")
    if await page.locator("#candidate_town").count() > 0:
        await page.locator("#candidate_town").fill("Paris")
    if await page.locator("#cand_adresse").count() > 0:
        await page.locator("#cand_adresse").fill("Paris, France")

    # Phone
    if await page.locator("#cand_telephone").count() > 0:
        await page.locator("#cand_telephone").fill("0753425809")

    # Origine candidature
    if await page.locator("#cand_origine_cand").count() > 0:
        await page.locator("#cand_origine_cand").select_option(value="018") # Réponses à annonces

    await asyncio.sleep(1)

    # Click submit
    print("[Gestmax] Submitting application...")
    submit_btn = page.locator("button:has-text('ENVOYER LA CANDIDATURE MAINTENANT'), input[value*='Envoyer la candidature']").first
    await submit_btn.click()
    
    for _ in range(15):
        await asyncio.sleep(1)
        if "merci" in (await page.content()).lower() or "confirm" in page.url or "success" in page.url or "upload/vacancy" not in page.url:
            break

    content = await page.content()
    is_success = "merci" in content.lower() or "candidature a bien été" in content.lower() or "enregistrée" in content.lower()
    print(f"[Gestmax] Result: is_success={is_success}, final_url={page.url}")
    return is_success, page.url

from ats_handlers.base_handler import BaseATSHandler

class GestmaxHandler(BaseATSHandler):
    ats_name = "Gestmax"
    domains = ["gestmax.fr", "mbda.gestmax.fr"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return any(d in domain for d in self.domains)

    async def apply(self, page, job, cover_letter_text: str):
        url = job.get("apply_url") or job.get("url")
        cl = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/MBDA_France_Cover_Letter.pdf")
        if not cl.exists():
            cl = self.cv_path
        ok, res_url = await apply_gestmax(page, url, str(cl))
        return ok, f"Gestmax submitted: {res_url}"

