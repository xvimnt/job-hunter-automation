import asyncio, os
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")

async def test_apply_isoft():
    url = "https://www.welcometothejungle.com/fr/companies/isoft/jobs/stage-de-fin-d-etudes-ia-generative-agents-f-h_saint-aubin"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until="networkidle", timeout=45000)
        
        # Click cookie banner
        try:
            accept = page.locator("#axeptio_btn_acceptAll, button:has-text('Accepter')").first
            if await accept.count() > 0:
                await accept.click()
                await asyncio.sleep(1)
        except Exception:
            pass

        # Look for apply button
        apply_btn = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
        print("Apply button count:", await apply_btn.count())
        if await apply_btn.count() > 0:
            print("Clicking postuler...")
            await apply_btn.click()
            await asyncio.sleep(2)
            
            # Check if modal or form opened
            print("Current URL:", page.url)
            inputs = await page.locator("input, textarea").all()
            print("Inputs visible:", len(inputs))
            for inp in inputs:
                name = await inp.get_attribute("name") or await inp.get_attribute("placeholder") or await inp.get_attribute("id")
                t = await inp.get_attribute("type")
                vis = await inp.is_visible()
                print(f"  input: {name} (type={t}, visible={vis})")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(test_apply_isoft())
