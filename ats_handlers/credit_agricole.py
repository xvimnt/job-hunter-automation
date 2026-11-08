import asyncio, os, re
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")
CL_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Credit_Agricole_Cover_Letter.pdf")

async def apply_credit_agricole(page, apply_url):
    print(f"\n[Crédit Agricole ATS] Navigating to: {apply_url}")
    await page.goto(apply_url, wait_until="networkidle", timeout=45000)
    await asyncio.sleep(2)

    # Cookie banner if present
    try:
        accept = page.locator("button.rgpd-btn-accept, button:has-text('ACCEPTER')").first
        if await accept.count() > 0:
            await accept.click()
            await asyncio.sleep(1)
    except Exception:
        pass

    # Civility: M.
    try:
        await page.evaluate("""() => {
            const rad = document.querySelector("input[name='apply_civility'][value='1']");
            if (rad) {
                rad.checked = true;
                rad.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }""")
    except Exception as e:
        print("[CA] Civility warn:", e)

    # Name fields
    await page.locator("input[name='apply_firstname']").fill("Javier")
    await page.locator("input[name='apply_lastname']").fill("Monterroso")
    await page.locator("input[name='apply_email']").fill("jvmonteros98@gmail.com")
    await page.locator("input[name='apply_phone']").fill("0753425809")

    # Upload files
    print("[CA] Uploading CV...")
    await page.locator("input[name='apply_cv_name']").set_input_files(str(CV_PATH))
    await asyncio.sleep(1)

    print("[CA] Uploading Cover Letter...")
    await page.locator("input[name='apply_motivation_name']").set_input_files(str(CL_PATH))
    await asyncio.sleep(1)

    # Check conditions
    print("[CA] Checking conditions...")
    await page.evaluate("""() => {
        const cond = document.getElementById("form-apply-conditions");
        if (cond) {
            cond.checked = true;
            cond.dispatchEvent(new Event('change', { bubbles: true }));
        }
    }""")

    await asyncio.sleep(1)

    # Submit using #applyBtn
    print("[CA] Submitting application...")
    btn = page.locator("#applyBtn").first
    await btn.click()

    for _ in range(15):
        await asyncio.sleep(1)
        body = (await page.inner_text("body")).lower()
        if "merci" in body or "confirm" in body or "transmise" in body or "enregistrée" in body or "merci" in page.url or "candidature-confirmation" in page.url:
            break

    body_text = await page.inner_text("body")
    is_success = any(w in body_text.lower() for w in ["merci", "bien été prise en compte", "transmise", "enregistrée", "remercie"]) or "confirmation" in page.url
    print(f"[CA] Result: is_success={is_success}, final_url={page.url}")
    return is_success, page.url

if __name__ == "__main__":
    async def main():
        url = "https://groupecreditagricole.jobs/fr/candidature-invite/stage---assistante-data-scientist--red-team-iasecurite-des-llms-hf-reference--2026-116066--/?id_origine=192788"
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            ok, final_url = await apply_credit_agricole(page, url)
            print("OK:", ok, "Final URL:", final_url)
            await page.screenshot(path="/Users/xvimnt/.local/share/job-hunter-agent/reports/credit_agricole_result.png")
            await browser.close()
    asyncio.run(main())
