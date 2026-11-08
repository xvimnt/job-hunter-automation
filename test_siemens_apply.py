import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")

async def test_siemens():
    url = "https://jobs.siemens.com/en_US/externaljobs/ApplicationMethods?folderId=526311&source=wttj"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        print("Loaded page:", await page.title())
        
        # Click cookie banner if exists
        try:
            accept = page.locator("#onetrust-accept-btn-handler, button:has-text('Accept')").first
            if await accept.count() > 0:
                await accept.click()
                await asyncio.sleep(1)
        except Exception:
            pass

        # Look for upload file or input[type="file"]
        file_input = page.locator("input[type='file']").first
        print("File input count:", await file_input.count())
        if await file_input.count() > 0:
            print("Uploading CV...")
            await file_input.set_input_files(str(CV_PATH))
            await asyncio.sleep(4)
            # Find continue button
            cont = page.locator("button:has-text('Continue'), a:has-text('Continue')").first
            print("Continue count:", await cont.count())
            if await cont.count() > 0:
                await cont.click()
                await page.wait_for_load_state("networkidle")
                await asyncio.sleep(3)
                print("After continue URL:", page.url)
                print("After continue title:", await page.title())
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(test_siemens())
