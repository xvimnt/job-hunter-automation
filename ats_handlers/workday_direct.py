import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")

async def test_trace():
    url = "https://careers.thalesgroup.com/fr/fr/apply?jobSeqNo=TGPTGWGLOBALR0344380EXTERNALFRFR&source=WORKDAY&apply&utm_source=jungle"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url)
        await asyncio.sleep(3)
        try:
            await page.locator("button#onetrust-accept-btn-handler, button:has-text(\"Accepter\")").first.click()
            await asyncio.sleep(1)
        except:
            pass

        # Use dispatchEvent for selects to trigger Aurelia two-way bindings!
        await page.locator("select#sourceType").select_option(value="Job Board")
        await page.locator("select#sourceType").dispatch_event("change")
        await asyncio.sleep(1)

        await page.locator("select#applicantSource").select_option(value="APPLICANT_SOURCE-3-810")
        await page.locator("select#applicantSource").dispatch_event("change")

        await page.locator("input[id=\"cntryFields.firstName\"]").fill("Javier")
        await page.locator("input[id=\"cntryFields.lastName\"]").fill("Monterroso")
        await page.locator("input[id=\"cntryFields.addressLine1\"]").fill("Paris")
        
        await page.locator("select[id=\"cntryFields.regionReference\"]").select_option(value="FRA-75")
        await page.locator("select[id=\"cntryFields.regionReference\"]").dispatch_event("change")
        
        await page.locator("input[id=\"cntryFields.postalCode\"]").fill("75001")
        await page.locator("input[id=\"email\"]").fill("jvmonteros98@gmail.com")
        
        await page.locator("select#deviceType").select_option(value="Mobile")
        await page.locator("select#deviceType").dispatch_event("change")
        
        await page.locator("input[id=\"phoneWidget.phoneNumber\"]").fill("+33753425809")

        await page.evaluate("""() => {
            const yes = document.getElementById("fitScoreYes");
            const no = document.getElementById("fitScoreNo");
            if (yes && !yes.checked) yes.click();
            if (no) {
                no.required = false;
                no.removeAttribute("required");
                no.removeAttribute("aria-required");
            }
        }""")

        await page.locator("input[type=\"file\"]").first.set_input_files(str(CV_PATH))
        await asyncio.sleep(2)

        # Click next
        await page.locator("#next").click()
        await asyncio.sleep(6)
        print("URL with change events:", page.url)

        # In step 2
        await page.locator("select[id*=\"genderIdentity\"]").select_option(label="Homme")
        await page.locator("select[id*=\"genderIdentity\"]").dispatch_event("change")
        await asyncio.sleep(1)

        await page.locator("#next").click()
        await asyncio.sleep(6)
        print("URL in step 3:", page.url)

        await page.locator("button:has-text(\"Soumettre\")").first.click()
        await asyncio.sleep(10)
        print("URL after Soumettre:", page.url)
        print("Snippet:", (await page.inner_text("body"))[:200])

        await browser.close()

asyncio.run(test_trace())
