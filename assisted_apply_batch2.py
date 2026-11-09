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
    print(f"👉 Monitoreando todas las pestañas cada 2 segundos...", flush=True)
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

# 1. JIMINI AI (WTTJ)
async def run_jimini(context):
    url = "https://www.welcometothejungle.com/fr/companies/jimini-ai/jobs/machine-learning-intern_paris/apply"
    cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Jimini_AI_AI_Engineer,_LLM_(Stagiaire,_A.md")
    cl_text = cl_path.read_text() if cl_path.exists() else ""

    page = await context.new_page()
    print(f"\n🚀 [OFERTA 1/3] JIMINI AI: AI Engineer, LLM", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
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
        print(f"Rellenado Jimini: {e}", flush=True)

    success_kw = ["candidature a bien été envoyée", "merci", "envoyée", "remercie"]
    done = await wait_for_success(context, "Pulsa 'Envoyer ma candidature' en Jimini AI", success_kw)
    if done:
        mark_applied("Jimini AI", "AI Engineer, LLM")
    await page.close()

# 2. AI BUILDERS (HelloWork)
async def run_ai_builders(context):
    url = "https://www.hellowork.com/fr-fr/emplois/74550662.html"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 2/3] AI BUILDERS: Analyste IA Générative et Agentique", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        postuler = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
        if await postuler.count() > 0:
            await postuler.click()
    except Exception:
        pass

    success_kw = ["merci", "candidature", "envoyée", "confirm", "félicitations"]
    done = await wait_for_success(context, "Adjunta CV / confirma postulación en HelloWork para AI Builders", success_kw)
    if done:
        mark_applied("AI Builders", "Analyste IA Générative et Agentique")
    await page.close()

# 3. DASSAULT SYSTÈMES (LinkedIn / 3DS Careers)
async def run_dassault(context):
    url = "https://fr.linkedin.com/jobs/view/stage-%E2%80%93-ing%C3%A9nieur-ia-%E2%80%93-g%C3%A9n%C3%A9ration-agentique-multimodale-f-h-at-dassault-syst%C3%A8mes-4488464405"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 3/3] DASSAULT SYSTÈMES: Ingénieur IA - Génération Agentique Multimodale", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
    except Exception:
        pass

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Inicia sesión en LinkedIn / Dassault y confirma la candidatura", success_kw)
    if done:
        mark_applied("Dassault Systèmes", "Génération Agentique Multimodale")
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

        try:
            await run_jimini(context)
        except Exception as e:
            print(f"Error en Jimini: {e}", flush=True)

        try:
            await run_ai_builders(context)
        except Exception as e:
            print(f"Error en AI Builders: {e}", flush=True)

        try:
            await run_dassault(context)
        except Exception as e:
            print(f"Error en Dassault: {e}", flush=True)

        await browser.close()
        print("\n🏁 ¡Ronda 2 de postulaciones finalizada!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
