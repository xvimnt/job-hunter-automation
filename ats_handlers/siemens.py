import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")

async def apply_siemens(folder_id: str = "526311", source: str = "wttj"):
    url = f"https://jobs.siemens.com/en_US/externaljobs/ApplicationMethods?folderId={folder_id}&source={source}"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        
        try:
            accept = page.locator('#onetrust-accept-btn-handler, button:has-text("Accept")').first
            if await accept.count() > 0:
                await accept.click()
                await asyncio.sleep(1)
        except Exception:
            pass

        # Step 1: Open file upload tab and attach CV
        await page.locator('#methodButton--file').click()
        await asyncio.sleep(2)
        await page.locator('input[type="file"]').set_input_files(str(CV_PATH))
        await asyncio.sleep(2)
        await page.locator('#uploadFileResume').click()
        await page.wait_for_load_state('networkidle')
        await asyncio.sleep(4)

        # Step 2: Register Form completion
        try:
            await page.locator('[id="42325"]').select_option('1')
        except Exception:
            pass

        await page.locator('[id="42329"]').fill('0753425809')

        # Country of citizenship: France via Select2
        await page.locator('.select2Container42331').click()
        await asyncio.sleep(1)
        search_inp = page.locator('input[aria-controls="select2-42331-results"]')
        await search_inp.fill('France')
        await asyncio.sleep(1)
        await page.locator('.select2-results__option:has-text("France")').first.click()

        # Location details
        await page.locator('[id="42332"]').select_option('74') # France
        await page.locator('[id="42333"]').fill('Île-de-France')
        await page.locator('[id="42334"]').fill('Paris')
        await page.locator('[id="42335"]').fill('Paris, France')
        await page.locator('[id="42336"]').fill('75015')

        # Mandatory resume upload schema input 42348
        await page.locator('[id="42348"]').set_input_files(str(CV_PATH))
        await asyncio.sleep(2)

        # Communication language: French
        await page.locator('[id="42355"]').select_option('1488516')

        # Security credentials
        pwd = 'SiemensCandidate2026!'
        await page.locator('[id="42358"]').fill(pwd)
        await page.locator('[id="42359"]').fill(pwd)
        await page.locator('[id="42361_811307"]').click(force=True)

        # Submit registration and application
        btn = page.locator('button[name="save"], button.saveButton, [id="42363-save"]').first
        await btn.click()
        await page.wait_for_load_state('networkidle')
        await asyncio.sleep(6)

        print("Final Siemens URL:", page.url)
        print("Final Siemens Title:", await page.title())
        await browser.close()

if __name__ == "__main__":
    asyncio.run(apply_siemens())
