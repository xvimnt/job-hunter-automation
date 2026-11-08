import asyncio
from playwright.async_api import async_playwright

async def run_mbda_login_apply():
    url = "https://mbda.gestmax.fr/apply/onestep/vacancy/20513"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        
        # In Form 0 (Déjà inscrit):
        form0 = page.locator("form").first
        await form0.locator("input[name='email']").fill("jvmonteros98@gmail.com")
        await form0.locator("input[name='password']").fill("MbdaPassword2026!")
        await form0.locator("input[value='SE CONNECTER'], button:has-text('SE CONNECTER')").click()
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(4)
        
        print("Logged in URL:", page.url)
        print("Logged in Title:", await page.title())
        body = await page.inner_text("body")
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        for l in lines[:25]:
            print("  ", l)
            
        await page.screenshot(path="/Users/xvimnt/.local/share/job-hunter-agent/reports/mbda_logged_in.png")
        await browser.close()

asyncio.run(run_mbda_login_apply())
