import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")
CL_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Credit_Agricole_Cover_Letter.pdf")

async def get_response_text():
    url = "https://groupecreditagricole.jobs/fr/candidature-invite/stage---assistante-data-scientist--red-team-iasecurite-des-llms-hf-reference--2026-116066--/?id_origine=192788"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        page.on("console", lambda m: print("Browser log:", m.text))
        
        await page.goto(url, wait_until="networkidle")
        try:
            await page.locator("button.rgpd-btn-accept").click()
            await asyncio.sleep(1)
        except Exception:
            pass

        # Select Monsieur (value=1020)
        await page.evaluate("""() => {
            const rad = document.querySelector("input[name='apply_civility'][value='1020']");
            if (rad) {
                rad.checked = true;
                rad.dispatchEvent(new Event('change', { bubbles: true }));
                const parent = rad.closest('div');
                if (parent) {
                    parent.setAttribute('aria-selected', 'true');
                    parent.click();
                }
            }
        }""")
        await page.locator("#apply_firstname").fill("Javier")
        await page.locator("#apply_lastname").fill("Monterroso")
        await page.locator("#apply_email").fill("jvmonteros98@gmail.com")
        await page.locator("#apply_phone").fill("0753425809")

        await page.locator("#apply_cv_name").set_input_files(str(CV_PATH))
        cv_card = page.locator(".input-container.upload.cv").first
        for _ in range(12):
            await asyncio.sleep(1)
            if await cv_card.get_attribute("data-url"):
                break

        await page.locator("#apply_motivation_name").set_input_files(str(CL_PATH))
        cl_card = page.locator(".input-container.upload.lm").first
        for _ in range(12):
            await asyncio.sleep(1)
            if await cl_card.get_attribute("data-url"):
                break

        await page.locator("label[for='form-apply-conditions']").click()
        await asyncio.sleep(1)

        # Hook XMLHttpRequest load to print full responseText
        await page.evaluate("""() => {
            const origSend = XMLHttpRequest.prototype.send;
            XMLHttpRequest.prototype.send = function(body) {
                this.addEventListener('load', function() {
                    console.log('XHR RESPONSE TEXT: ' + this.responseText);
                });
                return origSend.apply(this, arguments);
            };
        }""")

        btn = page.locator("#applyBtn")
        await btn.scroll_into_view_if_needed()
        await btn.click()
        await asyncio.sleep(8)
        await browser.close()

asyncio.run(get_response_text())
