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

# 1. BPCE INFOGERANCE & TECHNOLOGIES (WTTJ)
async def run_bpce(context):
    url = "https://www.welcometothejungle.com/fr/companies/bpce-infogerance-technologies/jobs/stage-ingenieur-securite-et-gouvernance-de-l-ia-agentique-f-h_charenton-le-pont/apply"
    cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/BPCE_INFOGERANCE_&_TECHNOLOGIES_Stage_-_Ingénieur_Sécurité_et_.md")
    cl_text = cl_path.read_text() if cl_path.exists() else ""

    page = await context.new_page()
    print(f"\n🚀 [OFERTA 1/2] BPCE: Ingénieur Sécurité et Gouvernance de l'IA Agentique", flush=True)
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
        print(f"Rellenado BPCE: {e}", flush=True)

    success_kw = ["candidature a bien été envoyée", "merci", "envoyée", "remercie"]
    done = await wait_for_success(context, "Pulsa 'Envoyer ma candidature' en BPCE", success_kw)
    if done:
        mark_applied("BPCE INFOGERANCE & TECHNOLOGIES", "Sécurité et Gouvernance de l'IA Agentique")
    await page.close()

# 2. ANSSI (WTTJ)
async def run_anssi(context):
    url = "https://www.welcometothejungle.com/fr/companies/anssi/jobs/stage-etude-de-la-securite-des-interfaces-d-accessibilite-et-d-ia-agentique-dans-les-systemes-android-et-ios-h-f_paris/apply"
    cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/ANSSI_–_Agence_nationale_de_la_sécurité_des_systèmes_d’information_Stage_–_«_Étude_de_la_sécurité.md")
    cl_text = cl_path.read_text() if cl_path.exists() else ""

    page = await context.new_page()
    print(f"\n🚀 [OFERTA 2/2] ANSSI: Sécurité des interfaces d'accessibilité et d'IA agentique", flush=True)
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
        print(f"Rellenado ANSSI: {e}", flush=True)

    success_kw = ["candidature a bien été envoyée", "merci", "envoyée", "remercie"]
    done = await wait_for_success(context, "Pulsa 'Envoyer ma candidature' en ANSSI", success_kw)
    if done:
        mark_applied("ANSSI – Agence nationale de la sécurité des systèmes d’information", "sécurité des interfaces")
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
            await run_bpce(context)
        except Exception as e:
            print(f"Error en BPCE: {e}", flush=True)

        try:
            await run_anssi(context)
        except Exception as e:
            print(f"Error en ANSSI: {e}", flush=True)

        await browser.close()
        print("\n🏁 ¡Ronda 3 de postulaciones finalizada!", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
