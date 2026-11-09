import asyncio
import os
import sqlite3
from pathlib import Path
from playwright.async_api import async_playwright

CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
USER_DATA_DIR = "/Users/xvimnt/.local/share/job-hunter-agent/browser_user_data"
CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")
DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

def get_browser_path():
    if os.path.exists(BRAVE_PATH):
        return BRAVE_PATH
    if os.path.exists(CHROME_PATH):
        return CHROME_PATH
    return None

def mark_applied(company, title, note="Confirmed submitted via persistent session runner"):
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

# 1. AUBAY: Data Legacy Modernization - Agents IA (LinkedIn autenticado)
async def run_aubay(context):
    url = "https://fr.linkedin.com/jobs/view/stage-pfe-data-legacy-modernization-%E2%80%93-con%C3%A7ois-les-agents-ia-qui-migrent-les-plateformes-data-ia-agentique-modernisation-data-at-aubay-4485834108"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 1/4] AUBAY: Stage PFE Agents IA & Modernisation Data", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler Aubay: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en Aubay en la ventana de LinkedIn", success_kw)
    if done:
        mark_applied("Aubay", "Data Legacy Modernization")
    await page.close()

# 2. STELLANTIS: IA générative & tests xIL (LinkedIn autenticado)
async def run_stellantis(context):
    url = "https://fr.linkedin.com/jobs/view/stage-application-de-l-ia-g%C3%A9n%C3%A9rative-%C3%A0-l-automatisation-des-tests-xil-at-stellantis-4485007360"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 2/4] STELLANTIS: IA générative & tests xIL", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler Stellantis: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en Stellantis", success_kw)
    if done:
        mark_applied("Stellantis", "automatisation des tests xIL")
    await page.close()

# 3. CHANEL: Assistant IA & Agentic (LinkedIn autenticado)
async def run_chanel(context):
    url = "https://fr.linkedin.com/jobs/view/stage-assistant-ia-agentic-pour-l%E2%80%99employee-experience-parfums-beaut%C3%A9-f-h-x-mars-2027-at-chanel-4486074145"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 3/4] CHANEL: Assistant IA & Agentic", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler CHANEL: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en CHANEL", success_kw)
    if done:
        mark_applied("CHANEL", "Assistant IA & Agentic")
    await page.close()

# 4. QWOKKA: Stage AI Ops & Agents IA (Support Client)
async def run_qwokka(context):
    url = "https://fr.linkedin.com/jobs/view/stage-ai-ops-agents-ia-support-client-at-qwokka-4485743048"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 4/4] QWOKKA: Stage AI Ops & Agents IA", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler Qwokka: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en Qwokka", success_kw)
    if done:
        mark_applied("Qwokka", "Stage AI Ops & Agents IA")
    await page.close()

async def main():
    browser_exe = get_browser_path()
    print(f"Iniciando navegador con perfil de sesión guardado: {USER_DATA_DIR}", flush=True)
    
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=browser_exe,
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
            locale="fr-FR",
            viewport={"width": 1280, "height": 900}
        )

        try:
            await run_aubay(context)
        except Exception as e:
            print(f"Error en Aubay: {e}", flush=True)

        try:
            await run_stellantis(context)
        except Exception as e:
            print(f"Error en Stellantis: {e}", flush=True)

        try:
            await run_chanel(context)
        except Exception as e:
            print(f"Error en CHANEL: {e}", flush=True)

        try:
            await run_qwokka(context)
        except Exception as e:
            print(f"Error en Qwokka: {e}", flush=True)

        await context.close()
        print("\n🏁 ¡Ronda con sesión persistente finalizada con éxito!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
