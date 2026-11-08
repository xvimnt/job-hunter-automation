import asyncio, sqlite3, re
from pathlib import Path
from playwright.async_api import async_playwright

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV.pdf")
DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

async def apply_thales_posting(page, title, apply_url):
    print(f"\n==========================================")
    print(f"Applying: {title}")
    print(f"URL: {apply_url}")
    print(f"==========================================")
    
    await page.goto(apply_url, wait_until="domcontentloaded", timeout=45000)
    await asyncio.sleep(3)

    # Invalidate / hide any GDPR or cookie banners completely
    await page.evaluate("""() => {
        const style = document.createElement('style');
        style.innerHTML = `
            section[ph-module="gdpr"], 
            .ppc-section, 
            #onetrust-consent-sdk,
            .ot-sdk-row,
            .cookie-banner {
                display: none !important;
                pointer-events: none !important;
                visibility: hidden !important;
            }
        `;
        document.head.appendChild(style);
        const gdpr = document.querySelector('section[ph-module="gdpr"]');
        if (gdpr) gdpr.remove();
        const ot = document.getElementById('onetrust-consent-sdk');
        if (ot) ot.remove();
    }""")
    await asyncio.sleep(1)

    # STEP 1: Check if we are on step 1 or redirected
    if "step=1" in page.url or "contactInformation" in page.url or "sourceType" in (await page.content()):
        print("[Step 1] Filling candidate details...")
        # Select sourceType -> Wait -> Select applicantSource
        try:
            st = page.locator("select#sourceType").first
            if await st.count() > 0:
                await st.select_option(value="Job Board")
                await st.dispatch_event("change")
                await asyncio.sleep(2)
                
            asrc = page.locator("select#applicantSource").first
            if await asrc.count() > 0:
                opts = await asrc.locator("option").all()
                target_val = None
                for opt in opts:
                    txt = (await opt.inner_text()).lower()
                    if "google" in txt or "jungle" in txt:
                        target_val = await opt.get_attribute("value")
                        break
                if target_val:
                    await asrc.select_option(value=target_val)
                elif len(opts) > 1:
                    await asrc.select_option(index=1)
                await asrc.dispatch_event("change")
                await asyncio.sleep(1)
        except Exception as e:
            print("[Step 1] Source select warn:", e)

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
                await loc.dispatch_event("change")

        # Region & City
        try:
            reg = page.locator("select[id='cntryFields.regionReference']").first
            if await reg.count() > 0:
                await reg.select_option(value="FRA-75")
                await reg.dispatch_event("change")
                await asyncio.sleep(1)
            
            city = page.locator("select[id='cntryFields.cityReference']").first
            if await city.count() > 0:
                await city.select_option(value="FRA-75-Paris")
                await city.dispatch_event("change")
        except Exception as e:
            print("[Step 1] Region/City warn:", e)

        # Device type
        try:
            dev = page.locator("select#deviceType").first
            if await dev.count() > 0:
                await dev.select_option(value="Mobile")
                await dev.dispatch_event("change")
        except Exception:
            pass

        # Disable fitScore validation requirement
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

        # Attach CV
        cv_input = page.locator("input[type='file']").first
        if await cv_input.count() > 0:
            await cv_input.set_input_files(str(CV_PATH))
            await asyncio.sleep(2)

        # Click next on Step 1
        print("[Step 1] Clicking #next to advance...")
        next_btn = page.locator("#next").first
        await next_btn.click()
        
        # Wait for Step 2 or Step 3 URL
        for _ in range(12):
            await asyncio.sleep(1)
            if "step=2" in page.url or "step=3" in page.url or "jobSpecificQuestions" in page.url or "voluntaryInformation" in page.url:
                break

    # Re-hide cookie banners just in case
    await page.evaluate("""() => {
        const gdpr = document.querySelector('section[ph-module="gdpr"]');
        if (gdpr) gdpr.remove();
        const ot = document.getElementById('onetrust-consent-sdk');
        if (ot) ot.remove();
    }""")

    # STEP 2: Check if questionnaire or voluntary information
    if "step=2" in page.url or "jobSpecificQuestions" in page.url or "voluntaryInformation" in page.url:
        print(f"[Step 2] Current URL: {page.url}")
        
        # Fill potential questionnaire fields using Playwright native actions
        # a: Duration (6 mois)
        sel_a = page.locator("select[id*='QUESTIONNAIRE-3-224-a']").first
        if await sel_a.count() > 0:
            await sel_a.select_option(value="QUESTION_MULTIPLE_CHOICE_ANSWER-3-1250")
            await sel_a.dispatch_event("change")

        # b: Start Date (2027-04-01)
        date_b = page.locator("input[id*='QUESTIONNAIRE-3-224-b']").first
        if await date_b.count() > 0:
            await date_b.fill("2027-04-01")
            await date_b.dispatch_event("change")

        # c: School (ECE Paris)
        txt_c = page.locator("input[id*='QUESTIONNAIRE-3-224-c']").first
        if await txt_c.count() > 0:
            await txt_c.fill("ECE Paris")
            await txt_c.dispatch_event("change")

        # d: Diploma (Bachelor en Intelligence Artificielle (BAC+3))
        txt_d = page.locator("input[id*='QUESTIONNAIRE-3-224-d']").first
        if await txt_d.count() > 0:
            await txt_d.fill("Bachelor en Intelligence Artificielle (BAC+3)")
            await txt_d.dispatch_event("change")

        # e: Diploma Level (Licence / Bachelor / BUT)
        sel_e = page.locator("select[id*='QUESTIONNAIRE-3-224-e']").first
        if await sel_e.count() > 0:
            await sel_e.select_option(value="QUESTION_MULTIPLE_CHOICE_ANSWER-3-1280")
            await sel_e.dispatch_event("change")

        # f: Geographic mobility (Île-de-France)
        cb_f = page.locator("input[id*='QUESTIONNAIRE-3-224-f-QUESTION_MULTIPLE_CHOICE_ANSWER-3-1293']").first
        if await cb_f.count() > 0:
            await cb_f.check()

        # g: Last year of study cycle (Oui)
        sel_g = page.locator("select[id*='QUESTIONNAIRE-3-224-g']").first
        if await sel_g.count() > 0:
            await sel_g.select_option(value="QUESTION_MULTIPLE_CHOICE_ANSWER-3-1295")
            await sel_g.dispatch_event("change")

        # Gender Identity if present
        g = page.locator("select[id*='genderIdentity']").first
        if await g.count() > 0:
            try:
                await g.select_option(label="Homme")
            except Exception:
                await g.select_option(index=1)
            await g.dispatch_event("change")

        await asyncio.sleep(1)

        # Advance from Step 2 to Step 3
        print("[Step 2] Clicking #next to advance to Review...")
        next_btn = page.locator("#next").first
        if await next_btn.count() > 0:
            await next_btn.click()
            for _ in range(12):
                await asyncio.sleep(1)
                if "step=3" in page.url or "applicationReview" in page.url:
                    break

    # Re-hide cookie banners
    await page.evaluate("""() => {
        const gdpr = document.querySelector('section[ph-module="gdpr"]');
        if (gdpr) gdpr.remove();
        const ot = document.getElementById('onetrust-consent-sdk');
        if (ot) ot.remove();
    }""")

    # STEP 3: Submit application on applicationReview
    print(f"[Step 3] Submitting application... Current URL: {page.url}")
    try:
        soumettre = page.locator("button:has-text('Soumettre'), input[type='submit']:has-text('Soumettre')").first
        await soumettre.wait_for(state="visible", timeout=12000)
        await soumettre.click()
    except Exception as e:
        print("[Step 3] Standard submit click failed, evaluating fallback:", e)
        await page.evaluate("""() => {
            const btns = Array.from(document.querySelectorAll("button, input[type=submit]"));
            const s = btns.find(b => (b.innerText && b.innerText.includes("Soumettre")) || (b.value && b.value.includes("Soumettre")));
            if (s) s.click();
        }""")

    # Wait for completion URL with explicit timeout
    for _ in range(15):
        await asyncio.sleep(1)
        if "applythankyou" in page.url or "status=success" in page.url or "status=offline-success" in page.url:
            break

    print(f"Final URL reached: {page.url}")
    
    # STRICT CONFIRMATION CHECK:
    # Must have status=success AND a valid Job_Application_ID (not undefined)
    is_success = "status=success" in page.url and "Job_Application_ID=undefined" not in page.url
    m = re.search(r'Job_Application_ID=([a-f0-9A-Z]+)', page.url)
    app_id = m.group(1) if m else None

    return is_success, app_id, page.url

async def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, title, notes FROM applications WHERE company = 'Thales' AND status = 'cover_letter_ready';")
    rows = c.fetchall()
    print(f"Starting batch application for {len(rows)} Thales opportunities...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        
        confirmed_count = 0
        for row_id, title, notes in rows:
            if not notes:
                continue
            match = re.search(r"https://careers\.thalesgroup\.com[^\s]+", notes)
            if not match:
                continue
            base_url = match.group(0).split("&step=")[0].split("applythankyou?")[0]
            if not base_url.endswith("/apply") and "apply?" not in base_url:
                # Extract jobSeqNo
                m_seq = re.search(r"jobSeqNo=(TGPTGWGLOBAL[A-Z0-9]+)", notes)
                if m_seq:
                    base_url = f"https://careers.thalesgroup.com/fr/fr/apply?jobSeqNo={m_seq.group(1)}&source=WORKDAY&apply=&utm_source=jungle"
                else:
                    continue

            context = await browser.new_context()
            page = await context.new_page()

            try:
                ok, app_id, final_url = await apply_thales_posting(page, title, base_url)
                if ok and app_id:
                    confirmed_count += 1
                    print(f"✅ CONFIRMED APPLICATION for {title}! Workday ID: {app_id}")
                    c.execute("""
                        UPDATE applications 
                        SET status = 'applied', applied_at = CURRENT_TIMESTAMP, notes = ?
                        WHERE id = ?
                    """, (f"Applied and confirmed on Workday: {final_url} (Application ID: {app_id})", row_id))
                    conn.commit()
                else:
                    print(f"⚠️ Incomplete or buffered application for {title} (URL: {final_url}) - NOT marked applied.")
            except Exception as e:
                print(f"❌ Error applying to {title}: {e}")

            await context.close()
            await asyncio.sleep(3)

        await browser.close()
        print(f"\n==========================================")
        print(f"🎉 Batch Finished: {confirmed_count} confirmed Workday applications submitted!")
        print(f"==========================================")

if __name__ == "__main__":
    asyncio.run(main())
