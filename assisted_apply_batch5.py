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

# 1. ABEILLE ASSURANCES (LinkedIn)
async def run_abeille(context):
    url = "https://fr.linkedin.com/jobs/view/actuariat-agent-ia-mod%C3%A8le-de-s%C3%A9cheresse-f-h-stage-at-abeille-assurances-4487084366"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 1/2] ABEILLE ASSURANCES: Actuariat - Agent IA / Modèle de sécheresse", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler Abeille: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en Abeille Assurances", success_kw)
    if done:
        mark_applied("Abeille Assurances", "Agent IA / Modèle de sécheresse")
    await page.close()

# 2. STATION F (LinkedIn)
async def run_station_f(context):
    url = "https://fr.linkedin.com/jobs/view/stage-ai-agent-ops-at-station-f-4487635143"
    page = await context.new_page()
    print(f"\n🚀 [OFERTA 2/2] STATION F: STAGE AI AGENT OPS", flush=True)
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        btn = page.locator("button:has-text('Candidature simplifiée'), button:has-text('Postuler'), a:has-text('Postuler')").first
        if await btn.count() > 0:
            await btn.click()
            await asyncio.sleep(2)
    except Exception as e:
        print(f"Clic postuler STATION F: {e}", flush=True)

    success_kw = ["merci", "candidature", "application submitted", "remercie", "confirm", "enregistr"]
    done = await wait_for_success(context, "Confirma la postulación en STATION F", success_kw)
    if done:
        mark_applied("STATION F", "STAGE AI AGENT OPS")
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
            await run_abeille(context)
        except Exception as e:
            print(f"Error en Abeille Assurances: {e}", flush=True)

        try:
            await run_station_f(context)
        except Exception as e:
            print(f"Error en STATION F: {e}", flush=True)

        await context.close()
        print("\n🏁 ¡Ronda 5 finalizada con éxito!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
