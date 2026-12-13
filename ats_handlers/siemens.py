import asyncio
from pathlib import Path
from typing import Dict, Any, Tuple
from playwright.async_api import async_playwright, Page
from ats_handlers.base_handler import BaseATSHandler

CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")


class SiemensHandler(BaseATSHandler):
    ats_name = "Siemens"
    domains = ["jobs.siemens.com"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "jobs.siemens.com" in domain or "jobs.siemens.com" in url

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        print(f"[{self.ats_name}] Loading portal: {url}", flush=True)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=35000)
            await asyncio.sleep(2.5)

            for sel in ["button#onetrust-accept-btn-handler", "button:has-text('Accept all')", "button:has-text('Accept')"]:
                try:
                    b = page.locator(sel).first
                    if await b.count() > 0 and await b.is_visible():
                        await b.click()
                        await asyncio.sleep(1)
                        break
                except Exception:
                    pass

            body_init = (await page.locator("body").inner_text()).lower()
            if any(k in body_init for k in ["already applied", "you have already applied", "déjà postulé"]):
                return True, f"Already applied on Siemens ({page.url})"
            if any(k in body_init for k in ["job is no longer available", "position has been filled", "no longer accepting"]):
                return False, "Siemens job closed"

            # On JobDetail page, follow authenticated Apply / Complete application link
            apply_link = page.locator(
                "a[href*='ContinueApplication']:visible, "
                "a[href*='ApplicationConfirmation']:visible, "
                "a[href*='ApplicationMethods']:visible, "
                "a:has-text('Complete application'):visible, "
                "a:has-text('Apply Now'):visible, "
                "a:text-is('Apply'):visible"
            ).first
            if await apply_link.count() > 0:
                href = await apply_link.get_attribute("href")
                if href:
                    await page.goto(href if href.startswith("http") else f"https://jobs.siemens.com{href}", wait_until="domcontentloaded", timeout=35000)
                else:
                    await apply_link.click()
                await asyncio.sleep(3)

            # Check if login page appeared
            if "login" in page.url.lower() and await page.locator("input[type='password']:visible").count() > 0:
                return False, f"Siemens session expired (login required: {page.url})"

            # Multi-step authenticated Avature wizard
            uploaded_urls = set()
            for step in range(8):
                body_now = (await page.locator("body").inner_text()).lower()
                if any(k in body_now for k in [
                    "thank you for your application", "application has been submitted",
                    "application successfully submitted", "your application is complete",
                    "merci pour votre candidature", "we have received your application"
                ]):
                    return True, f"Confirmed Siemens submission on {page.url}"

                # Upload CV if visible file input and not yet uploaded on this step URL (or required error shown)
                if self.cv_path.exists():
                    try:
                        f_inp = page.locator("input[type='file']:visible").first
                        needs_cv = (
                            page.url not in uploaded_urls
                            or "this field is required" in body_now
                            or "javier_monterroso" not in body_now
                        )
                        if await f_inp.count() > 0 and needs_cv:
                            await f_inp.set_input_files(str(self.cv_path))
                            uploaded_urls.add(page.url)
                            await asyncio.sleep(3)
                    except Exception:
                        pass

                # Fill visible empty required inputs, selects, radios, declaration checkboxes
                try:
                    await page.evaluate("""(cand) => {
                        const inps = Array.from(document.querySelectorAll("input[type='text'], input[type='email'], input[type='tel'], textarea"));
                        for (const el of inps) {
                            if (el.offsetParent === null || el.disabled || el.readOnly) continue;
                            const lbl = ((el.labels && el.labels[0] ? el.labels[0].innerText : '') + ' ' + (el.closest('div, tr')?.innerText || '')).toLowerCase();
                            const cur = (el.value || '').trim();
                            if (lbl.includes('currency') || lbl.includes('devise')) {
                                if (cur === 'EUR') continue;
                                el.value = 'EUR';
                            } else if (lbl.includes('salary') || lbl.includes('compensation') || lbl.includes('salaire')) {
                                if (/^\\d+$/.test(cur)) continue;
                                el.value = '18000';
                            } else {
                                if (cur) continue;
                                const req = el.required || el.getAttribute('aria-required') === 'true' || lbl.includes('*');
                                if (!req && el.tagName !== 'TEXTAREA') continue;
                                if (lbl.includes('phone') || lbl.includes('téléphone')) el.value = cand.phone_local;
                                else if (lbl.includes('city') || lbl.includes('ville')) el.value = cand.city;
                                else if (lbl.includes('postal') || lbl.includes('zip')) el.value = cand.postal_code;
                                else if (lbl.includes('school') || lbl.includes('university')) el.value = cand.school;
                                else el.value = 'Disponible immédiatement pour un stage de 6 mois (ECE Paris).';
                            }
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                        const selects = Array.from(document.querySelectorAll("select"));
                        for (const s of selects) {
                            if (s.offsetParent === null || (s.value && s.selectedIndex > 0)) continue;
                            const opts = Array.from(s.options).filter(o => o.value && !o.disabled && !o.text.toLowerCase().includes('select'));
                            if (!opts.length) continue;
                            const lbl = (s.closest('div, tr')?.innerText || '').toLowerCase();
                            let pick = null;
                            if (lbl.includes('country') || lbl.includes('pays')) pick = opts.find(o => o.text.toLowerCase().includes('france'));
                            else if (lbl.includes('language') || lbl.includes('langue')) pick = opts.find(o => o.text.toLowerCase().includes('english') || o.text.toLowerCase().includes('french'));
                            else if (lbl.includes('disability') || lbl.includes('sponsor') || lbl.includes('visa')) pick = opts.find(o => o.text.toLowerCase() === 'no' || o.text.toLowerCase() === 'non');
                            else pick = opts.find(o => o.text.toLowerCase() === 'yes' || o.text.toLowerCase() === 'oui');
                            s.value = (pick || opts[0]).value;
                            s.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                        const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
                        const cbGroups = {};
                        for (const cb of cbs) {
                            if (cb.offsetParent === null) continue;
                            const lbl = (cb.closest('div, label, tr, fieldset')?.innerText || '').toLowerCase();
                            if (cb.required || cb.getAttribute('aria-required') === 'true' || lbl.includes('declare') || lbl.includes('consent') || lbl.includes('agree') || lbl.includes('privacy')) {
                                if (!cb.checked) cb.click();
                                continue;
                            }
                            if (cb.name) {
                                cbGroups[cb.name] = cbGroups[cb.name] || [];
                                cbGroups[cb.name].push(cb);
                            }
                        }
                        for (const grp of Object.values(cbGroups)) {
                            if (!grp.some(c => c.checked)) {
                                const yesCb = grp.find(c => (c.labels && c.labels[0] ? c.labels[0].innerText : '').toLowerCase().includes('yes')) || grp[0];
                                if (yesCb && !yesCb.checked) yesCb.click();
                            }
                        }
                    }""", self.candidate)
                except Exception:
                    pass

                # Check Continue / Next buttons BEFORE Submit (Avature uses name='save' on Continue > buttons!)
                next_btn = page.locator(
                    "button[name='next']:visible, button:has-text('Continue'):visible, "
                    "button:has-text('Next'):visible, input[type='submit'][value*='Continue']:visible"
                ).first
                if await next_btn.count() > 0:
                    print(f"[{self.ats_name}] Clicking Continue (step {step+1})...", flush=True)
                    await next_btn.scroll_into_view_if_needed()
                    await next_btn.click()
                    await asyncio.sleep(3.5)
                    continue

                # Check for final Submit / Send / Apply buttons
                submit_btn = page.locator(
                    "button:has-text('Submit application'):visible, button:has-text('Submit'):visible, "
                    "button:has-text('Send application'):visible, input[type='submit'][value*='Submit']:visible, "
                    "button[name='save']:visible, button.saveButton:visible"
                ).first
                if await submit_btn.count() > 0:
                    print(f"[{self.ats_name}] Clicking Submit (step {step+1})...", flush=True)
                    await submit_btn.scroll_into_view_if_needed()
                    await submit_btn.click()
                    await asyncio.sleep(5)
                    body_after = (await page.locator("body").inner_text()).lower()
                    if any(k in body_after for k in [
                        "thank you", "submitted", "application is complete",
                        "merci", "we have received your application", "already applied"
                    ]):
                        return True, f"Confirmed Siemens submission on {page.url}"
                    continue
                break

            return False, f"Siemens application not confirmed (URL: {page.url})"
        except Exception as e:
            return False, str(e)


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
