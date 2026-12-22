"""
Standalone handler for Helsing embedded Greenhouse application forms (helsing.ai/jobs/*).
Follows BaseATSHandler; intentionally not registered in registry.py by subagent.
"""

import asyncio
from typing import Dict, Any, Tuple
from playwright.async_api import Page
from ats_handlers.base_handler import BaseATSHandler
from ats_handlers.blocker_detector import detect_blocker


class HelsingHandler(BaseATSHandler):
    ats_name = "Helsing"
    domains = ["helsing.ai"]

    async def can_handle(self, domain: str, url: str) -> bool:
        return "helsing.ai" in domain.lower() or "helsing.ai/jobs/" in url.lower()

    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        url = job.get("apply_url") or job.get("url")
        await page.goto(url, wait_until="domcontentloaded", timeout=40000)
        await asyncio.sleep(3)

        blk = await detect_blocker(page)
        if blk["kind"] in ("captcha", "account_required", "closed"):
            return False, f"{blk['kind']}: {blk['reason']}"

        # Fill basic inputs
        await page.locator("input[name='first_name']").first.fill(self.candidate["first_name"])
        await page.locator("input[name='last_name']").first.fill(self.candidate["last_name"])
        await page.locator("input[name='email']").first.fill(self.candidate["email"])
        ph = page.locator("input[name='phone_number']").first
        if await ph.count() > 0:
            await ph.fill(self.candidate["phone"])

        # Upload Resume (first file input)
        if self.cv_path.exists():
            fi = page.locator("input[type='file']").first
            if await fi.count() > 0:
                await fi.set_input_files(str(self.cv_path))
                await asyncio.sleep(1.5)

        # Privacy consent checkbox
        consent = page.locator("input[type='checkbox']").first
        if await consent.count() > 0 and not await consent.is_checked():
            await consent.check(force=True)
            await asyncio.sleep(0.3)

        # Office multi-select button ("Please select one ore more")
        office_btn = page.locator("button.form-like-select, button:has-text('Please select')").first
        if await office_btn.count() > 0:
            await office_btn.click()
            await asyncio.sleep(0.6)
            paris_opt = page.locator("li:has-text('Paris'), label:has-text('Paris'), [role='option']:has-text('Paris'), div:has-text('Paris')").last
            if await paris_opt.count() > 0 and await paris_opt.is_visible():
                await paris_opt.click()
            else:
                any_opt = page.locator("li input[type='checkbox'], [role='option']").first
                if await any_opt.count() > 0:
                    await any_opt.click(force=True)
            await asyncio.sleep(0.4)
            await page.keyboard.press("Escape")

        # Fill custom text fields based on label
        text_inps = page.locator("input[type='text']:visible")
        for i in range(await text_inps.count()):
            el = text_inps.nth(i)
            nm = (await el.get_attribute("name") or "").lower()
            if nm in ("first_name", "last_name"):
                continue
            if (await el.input_value()).strip():
                continue
            lbl = (await el.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : (e.closest('div')?.innerText || ''))")).lower()
            if "country" in lbl or "residence" in lbl:
                await el.fill("France")
            elif "clearance" in lbl:
                await el.fill("No")
            elif "notice" in lbl:
                await el.fill("Immediate (part-time) / April 2027 (full-time CDI)")
            else:
                await el.fill("No")

        # Answer radio groups cleanly (right to work -> Yes, relocation -> Yes, Metaview recording -> Yes/No)
        await page.evaluate("""() => {
            const radios = Array.from(document.querySelectorAll("input[type='radio']"));
            const names = new Set(radios.map(r => r.name).filter(Boolean));
            for (const n of names) {
                const grp = radios.filter(r => r.name === n);
                if (grp.some(r => r.checked)) continue;
                const yes = grp.find(r => r.value === '1');
                const no = grp.find(r => r.value === '0');
                const qText = (grp[0].closest('fieldset, div')?.parentElement?.innerText || '').toLowerCase();
                const pick = qText.includes('metaview') ? (no || yes || grp[0]) : (yes || grp[0]);
                pick.click();
            }
        }""")
        await asyncio.sleep(1.0)

        submit_btn = page.locator("button[type='submit']:has-text('Send application')").first
        if await submit_btn.count() == 0:
            return False, "Helsing Send application button not found"
        if await submit_btn.is_disabled():
            return False, "Helsing Send application button remained disabled after filling form"

        api_statuses = []

        def _on_resp(r):
            if "/api/apply" in r.url and r.request.method == "POST":
                api_statuses.append(r.status)

        page.on("response", _on_resp)
        await submit_btn.scroll_into_view_if_needed()
        await submit_btn.click()
        await asyncio.sleep(6)

        if any(s in (200, 201) for s in api_statuses):
            return True, f"Confirmed POST /api/apply ({api_statuses[0]}) on {page.url}"

        blk_after = await detect_blocker(page)
        if blk_after["kind"] == "captcha":
            return False, f"captcha: {blk_after['reason']}"

        body = (await page.inner_text("body")).lower()
        ok = ["thank you for applying", "thanks for applying", "application received", "application has been submitted", "we have received your application"]
        if any(m in body for m in ok) or "confirmation" in page.url.lower():
            return True, f"Confirmed on {page.url}"
        return False, f"Not confirmed on {page.url}"
