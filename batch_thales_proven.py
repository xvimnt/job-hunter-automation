import asyncio, sqlite3, re
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")
DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

async def apply_one(page, title, url):
    print(f"\n==========================================")
    print(f"Applying: {title}")
    print(f"URL: {url}")
    print(f"==========================================")
    
    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await asyncio.sleep(3)

    try:
        accept_btn = page.locator("button#onetrust-accept-btn-handler, button:has-text('Accepter')").first
        if await accept_btn.count() > 0 and await accept_btn.is_visible():
            await accept_btn.click()
            await asyncio.sleep(1)
    except Exception:
        pass

    # STEP 1: Selects with dispatch_event('change')
    try:
        st = page.locator("select#sourceType").first
        if await st.count() > 0:
            await st.select_option(value="Job Board")
            await st.dispatch_event("change")
            await asyncio.sleep(1)

        asrc = page.locator("select#applicantSource").first
        if await asrc.count() > 0:
            wttj_opt = asrc.locator("option:has-text('Welcome to the jungle')").first
            if await wttj_opt.count() > 0:
                val = await wttj_opt.get_attribute("value")
                await asrc.select_option(value=val)
            else:
                await asrc.select_option(index=1)
            await asrc.dispatch_event("change")
    except Exception as e:
        print("Source select error:", e)

    # Personal fields
    fields = [
        ("input[id='cntryFields.firstName']", "Javier"),
        ("input[id='cntryFields.lastName']", "Monterroso"),
        ("input[id='cntryFields.addressLine1']", "Paris"),
        ("input[id='cntryFields.postalCode']", "75001"),
        ("input[id='email']", "jvmonteros98@gmail.com"),
        ("input[id='phoneWidget.phoneNumber']", "+33753425809"),
    ]
    for sel, val in fields:
        loc = page.locator(sel).first
        if await loc.count() > 0:
            await loc.fill(val)

    reg = page.locator("select[id='cntryFields.regionReference']").first
    if await reg.count() > 0:
        await reg.select_option(value="FRA-75")
        await reg.dispatch_event("change")

    dev = page.locator("select#deviceType").first
    if await dev.count() > 0:
        await dev.select_option(value="Mobile")
        await dev.dispatch_event("change")

    # FitScore JS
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

    # Upload CV
    await page.locator("input[type=\"file\"]").first.set_input_files(str(CV_PATH))
    await asyncio.sleep(2)

    # Click Next (Step 1 -> Step 2)
    print("Advancing to Step 2...")
    await page.locator("#next").click()
    # Wait for step 2 URL
    for _ in range(12):
        await asyncio.sleep(1)
        if "step=2" in page.url or "voluntaryInformation" in page.url:
            break

    # STEP 2: Gender
    try:
        g = page.locator("select[id*='genderIdentity']").first
        if await g.count() > 0:
            await g.select_option(label="Homme")
            await g.dispatch_event("change")
            await asyncio.sleep(1)
    except Exception:
        pass

    print("Advancing to Step 3 (Review)...")
    await page.locator("#next").click()
    # Wait for step 3 URL
    for _ in range(12):
        await asyncio.sleep(1)
        if "step=3" in page.url or "applicationReview" in page.url:
            break

    # STEP 3: Soumettre
    print("Clicking Soumettre...")
    try:
        soumettre = page.locator("button:has-text('Soumettre'), input[type='submit']:has-text('Soumettre')").first
        await soumettre.wait_for(state="visible", timeout=15000)
        await soumettre.click()
    except Exception:
        print("Fallback click via evaluate...")
        await page.evaluate("""() => {
            const btns = Array.from(document.querySelectorAll("button, input[type=submit]"));
            const s = btns.find(b => b.innerText.includes("Soumettre") || b.value === "Soumettre");
            if (s) s.click();
        }""")

    # Wait for thank you URL or confirmation
    for _ in range(15):
        await asyncio.sleep(1)
        if "applythankyou" in page.url or "status=success" in page.url:
            break

    body_text = (await page.inner_text("body")).lower()
    success = "applythankyou" in page.url or "status=" in page.url or "merci" in body_text or "demande réussie" in body_text
    print(f"Result: {success} (URL: {page.url[:80]}...)")
    return success, page.url

async def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, title, notes FROM applications WHERE company = 'Thales' AND status = 'cover_letter_ready';")
    rows = c.fetchall()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        
        submitted = 0
        for row_id, title, notes in rows:
            if not notes:
                continue
            match = re.search(r"https://careers\.thalesgroup\.com[^\s]+", notes)
            if not match:
                continue
            url = match.group(0)

            context = await browser.new_context()
            page = await context.new_page()

            try:
                ok, final_url = await apply_one(page, title, url)
                if ok:
                    submitted += 1
                    c.execute("""
                        UPDATE applications 
                        SET status = 'applied', applied_at = CURRENT_TIMESTAMP, notes = ?
                        WHERE id = ?
                    """, (f"Applied and confirmed on Workday: {final_url}", row_id))
                    conn.commit()
                    c.execute("UPDATE ats_automations SET success_count = success_count + 1, last_success = CURRENT_TIMESTAMP WHERE domain = 'careers.thalesgroup.com';")
                    conn.commit()
            except Exception as e:
                print(f"Error on {title}: {e}")

            await context.close()
            await asyncio.sleep(4)

        await browser.close()
        print(f"\n==========================================")
        print(f"🎉 Fully completed: {submitted} applications confirmed!")
        print(f"==========================================")

asyncio.run(main())
