import asyncio
from playwright.async_api import async_playwright

async def run_mbda_inspect():
    url = "https://mbda.gestmax.fr/cv/upload/vacancy/20513/media/435"
    cv = "/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf"
    cl = "/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/MBDA_France_Cover_Letter.pdf"
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        
        file_inputs = await page.locator("input[type='file']").all()
        await file_inputs[0].set_input_files(cv)
        await asyncio.sleep(2)
        await file_inputs[1].set_input_files(cl)
        await asyncio.sleep(2)
        
        await page.locator("#submit").first.click()
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(3)
        print("Step 2 URL:", page.url)

        # Fill Step 2
        await page.locator("#candidate_email2").fill("jvmonteros98@gmail.com")
        await page.locator("#candidate_password").fill("MbdaPassword2026!")
        await page.locator("#candidate_password2").fill("MbdaPassword2026!")
        await page.locator("#cand_gender").select_option(value="001")
        await page.locator("#candidate_first_name").fill("Javier")
        await page.locator("#candidate_last_name").fill("Monterroso")
        await page.locator("#candidate_zip").fill("75001")
        await page.locator("#candidate_town").fill("Paris")
        await page.locator("#cand_adresse").fill("Paris, France")
        await page.locator("#cand_telephone").fill("0753425809")
        await page.locator("#cand_origine_cand").select_option(value="018")

        # Check nationalite1
        if await page.locator("#cand_nationalite1").count() > 0:
            await page.locator("#cand_nationalite1").select_option(value="035") # Espagnol (EU)

        await asyncio.sleep(1)
        
        submit_btn = page.locator("button:has-text('ENVOYER LA CANDIDATURE MAINTENANT'), input[value*='Envoyer la candidature']").first
        await submit_btn.click()
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(4)
        
        print("Post-submission URL:", page.url)
        print("Post-submission Title:", await page.title())
        body_text = await page.inner_text("body")
        lines = [l.strip() for l in body_text.split("\n") if l.strip()]
        for l in lines[:20]:
            print("  ", l)
            
        await page.screenshot(path="/Users/xvimnt/.local/share/job-hunter-agent/reports/mbda_post_submission.png")
        await browser.close()

asyncio.run(run_mbda_inspect())
