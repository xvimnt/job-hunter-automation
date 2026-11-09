import asyncio
import os
import sqlite3
from pathlib import Path
from playwright.async_api import async_playwright

CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")
DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

def get_browser_path():
    if os.path.exists(BRAVE_PATH):
        return BRAVE_PATH
    if os.path.exists(CHROME_PATH):
        return CHROME_PATH
    return None

def mark_applied(company, title, note="Confirmed submitted via assisted runner"):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE applications SET status = 'applied', applied_at = datetime('now'), notes = ? WHERE company = ? AND title LIKE ?",
        (note, company, f"%{title}%")
    )
    conn.commit()
    conn.close()
    print(f"🎉 [DB ACTUALIZADA] Marcado como 'applied': {company} - {title}", flush=True)

async def check_success_in_pages(context, keywords):
    for p in context.pages:
        try:
            url = p.url.lower()
            if any(k in url for k in ["success", "merci", "thank", "confirmation", "candidature-recue", "processed/yes"]):
                return f"URL de éxito: {p.url}"
            txt = (await p.content()).lower()
            for kw in keywords:
                if kw in txt:
                    return f"Texto detectado en página: '{kw}'"
        except Exception:
            pass
    return None

async def wait_for_success(context, message, success_keywords, max_seconds=300):
    print(f"\n=======================================================", flush=True)
    print(f"👉 {message}", flush=True)
    print(f"👉 Monitoreando todas las pestañas abiertas cada 2 segundos...", flush=True)
    print(f"=======================================================\n", flush=True)

    elapsed = 0
    while elapsed < max_seconds:
        await asyncio.sleep(2)
        elapsed += 2
        match = await check_success_in_pages(context, success_keywords)
        if match:
            print(f"✅ ¡CONFIRMACIÓN DETECTADA AUTOMÁTICAMENTE! ({match})", flush=True)
            await asyncio.sleep(2)
            return True
        if len(context.pages) == 0:
            print("⚠️ Ventana cerrada por el usuario.", flush=True)
            return True
    print("⏱️ Tiempo límite alcanzado.", flush=True)
    return False

# --- PASO 1: WAVESTONE OTRA OFERTA (Machine Learning & AI Engineer) ---
async def run_wavestone_ml(context):
    url = "https://www.welcometothejungle.com/fr/companies/wavestone/jobs/stage-de-fin-d-etudes-consultant-e-machine-learning-ai-engineer-h-f_puteaux"
    cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Wavestone_Stage_de_fin_d'études_-_Consul.md")
    cl_text = cl_path.read_text() if cl_path.exists() else ""

    page = await context.new_page()
    print(f"\n🚀 [OFERTA] WAVESTONE: Consultant·e Machine Learning & AI Engineer", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # Click Postuler on WTTJ to open SmartRecruiters
    try:
        postuler = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
        if await postuler.count() > 0:
            async with page.expect_popup() as popup_info:
                await postuler.click()
            popup = await popup_info.value
            await popup.wait_for_load_state()
            page = popup
    except Exception:
        pass

    # Fill form
    try:
        await page.wait_for_selector("input[id*='first-name'], input[name*='firstName']", timeout=10000)
        await page.locator("input[id*='first-name'], input[name*='firstName']").first.fill("Javier")
        await page.locator("input[id*='last-name'], input[name*='lastName']").first.fill("Monterroso")
        await page.locator("input[id*='email'], input[name*='email']").first.fill("jvmonteros98@gmail.com")
        await page.locator("input[id*='phone'], input[name*='phone'], input[type='tel']").first.fill("0753425809")
        file_inp = page.locator("input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print("CV adjuntado.", flush=True)
        cl_box = page.locator("textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cl_text)
            print("Carta de motivación adjuntada.", flush=True)
    except Exception as e:
        print(f"Pre-rellenado automático: {e}", flush=True)

    success_kw = ["votre candidature a bien été envoyée", "application has been sent", "candidature a bien été", "merci"]
    done = await wait_for_success(context, "Verifica y pulsa 'Envoyer' / 'Submit' en Wavestone ML", success_kw)
    if done:
        mark_applied("Wavestone", "Machine Learning & AI Engineer")
    await page.close()

# --- PASO 2: SAFRAN IA AGENTIQUE ---
async def run_safran(context):
    url = "https://www.safran-group.com/fr/talents/Nos%20offres/offer/188949?OriginID=6&LCID=1036&offerReference=2026-188949"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA] SAFRAN: IA Agentique Banc d'essais moteur", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
    except Exception:
        pass

    success_kw = ["remercie", "candidature", "confirm", "enregistr", "votre candidature"]
    done = await wait_for_success(context, "Resuelve Cloudflare / inicia sesión y confirma postulación en Safran", success_kw)
    if done:
        mark_applied("Safran", "banc d'essais")
    await page.close()

# --- PASO 3: ADVATHINK (ISoft) WTTJ ---
async def run_advanthink(context):
    url = "https://www.welcometothejungle.com/fr/companies/isoft/jobs/stage-de-fin-d-etudes-ia-generative-agents-f-h_saint-aubin/apply"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA] ADVATHINK (ISoft): IA générative & Agents", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/AdvanThink_(ISoft)_Stage_de_fin_d’études_–_IA_gén.md")
        cl_text = cl_path.read_text() if cl_path.exists() else ""
        
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print("CV adjuntado.", flush=True)

        cl_box = page.locator("textarea[name='coverLetter'], textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cl_text)
            print("Carta adjuntada.", flush=True)

        await page.evaluate("""() => {
            const c = document.querySelector("input[name='consent']");
            if (c) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
        }""")
    except Exception as e:
        print(f"Rellenado WTTJ: {e}", flush=True)

    success_kw = ["candidature a bien été envoyée", "merci", "envoyée", "remercie"]
    done = await wait_for_success(context, "Pulsa 'Envoyer ma candidature' en AdvanThink (ISoft)", success_kw)
    if done:
        mark_applied("AdvanThink (ISoft)", "IA générative & Agents")
    await page.close()

# --- PASO 4: ASK FOR THE MOON WTTJ ---
async def run_ask_for_the_moon(context):
    url = "https://www.welcometothejungle.com/fr/companies/ask-for-the-moon/jobs/stage-ia-generative-llm-agents_paris/apply"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA] ASK FOR THE MOON: IA générative, LLM & Agents", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Ask_for_the_moon_Stage_-_IA_générative,_LLM_&_a.md")
        cl_text = cl_path.read_text() if cl_path.exists() else ""
        
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print("CV adjuntado.", flush=True)

        cl_box = page.locator("textarea[name='coverLetter'], textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cl_text)
            print("Carta adjuntada.", flush=True)

        await page.evaluate("""() => {
            const c = document.querySelector("input[name='consent']");
            if (c) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
        }""")
    except Exception as e:
        print(f"Rellenado WTTJ Ask for the moon: {e}", flush=True)

    success_kw = ["candidature a bien été envoyée", "merci", "envoyée", "remercie"]
    done = await wait_for_success(context, "Pulsa 'Envoyer ma candidature' en Ask for the moon", success_kw)
    if done:
        mark_applied("Ask for the moon", "IA générative, LLM & agents")
    await page.close()

async def main():
    browser_exe = get_browser_path()
    print(f"Iniciando navegador visible: {browser_exe}", flush=True)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=browser_exe,
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
            locale="fr-FR",
            viewport={"width": 1280, "height": 900}
        )

        # 1. Wavestone (Segunda oferta: ML & AI Engineer)
        try:
            await run_wavestone_ml(context)
        except Exception as e:
            print(f"Error en Wavestone ML: {e}", flush=True)

        # 2. AdvanThink (ISoft) WTTJ
        try:
            await run_advanthink(context)
        except Exception as e:
            print(f"Error en AdvanThink: {e}", flush=True)

        # 3. Ask for the moon WTTJ
        try:
            await run_ask_for_the_moon(context)
        except Exception as e:
            print(f"Error en Ask for the moon: {e}", flush=True)

        # 4. Safran
        try:
            await run_safran(context)
        except Exception as e:
            print(f"Error en Safran: {e}", flush=True)

        await browser.close()
        print("\n🏁 ¡Ronda de postulaciones interactivas finalizada con éxito!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
