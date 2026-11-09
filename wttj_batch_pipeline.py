import asyncio
import os
import sqlite3
from pathlib import Path
from playwright.async_api import async_playwright
from wttj_form_autofill import fill_wttj_form, get_browser, USER_DATA_DIR, DB_PATH

def mark_applied(company, title, note="Confirmed official WTTJ submission with full autofill"):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE applications SET status = 'applied', applied_at = datetime('now'), notes = ? WHERE company = ? AND title LIKE ?",
        (note, company, f"%{title}%")
    )
    conn.commit()
    conn.close()
    print(f"\n🎉 [DB ACTUALIZADA] Marcado como 'applied': {company} - {title}", flush=True)

async def process_wttj_job(page, company, title, url, cl_path):
    print("\n" + "="*70, flush=True)
    print(f"🎯 WTTJ POSTULACIÓN EN CURSO: {company} - {title}", flush=True)
    print(f"🔗 URL: {url}", flush=True)
    print("="*70, flush=True)

    # Reusar la MISMA pestaña única
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # Comprobar si ya está 'Envoyée'
    txt_initial = (await page.content()).lower()
    if "envoyée" in txt_initial:
        btns = [b.strip() for b in await page.locator("button").all_inner_texts() if b.strip()]
        if any("envoyée" in b.lower() for b in btns):
            print(f"⏩ {company} ya figura con estado 'Envoyée' en WTTJ. Marcando en BD...", flush=True)
            mark_applied(company, title, "Detected existing Envoyée status on WTTJ")
            return True

    # Click Postuler si aparece el botón en la descripción
    try:
        apply_btn = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
        if await apply_btn.count() > 0:
            print("Clic en 'Postuler'...", flush=True)
            await apply_btn.click()
            await asyncio.sleep(3)
    except Exception as e:
        print(f"Info clic postuler: {e}", flush=True)

    cl_text = Path(cl_path).read_text() if cl_path and Path(cl_path).exists() else ""
    
    # Autofill fields and automatically submit
    await fill_wttj_form(page, cl_text)

    print("👉 Verificando confirmación de envío en pantalla...", flush=True)

    # Wait for confirmation on screen
    submitted = False
    for _ in range(30): # max 60s
        await asyncio.sleep(2)
        try:
            txt = (await page.content()).lower()
            if any(k in txt for k in ["candidature a bien été envoyée", "votre candidature a été prise en compte", "candidature envoyée", "envoyée"]):
                print(f"\n🎉 ¡CONFIRMACIÓN OFICIAL DETECTADA PARA {company}!", flush=True)
                mark_applied(company, title)
                submitted = True
                await asyncio.sleep(3)
                break
        except Exception:
            pass

    return submitted

async def main():
    browser_exe = get_browser()
    print(f"Iniciando pipeline WTTJ con navegador visible: {browser_exe}", flush=True)

    jobs = [
        (
            "ANSSI – Agence nationale de la sécurité des systèmes d’information",
            "Stage – « Étude de la sécurité des interfaces d’accessibilité et d’IA agentique dans les systèmes Android et iOS » - H/F",
            "https://www.welcometothejungle.com/fr/companies/anssi/jobs/stage-etude-de-la-securite-des-interfaces-d-accessibilite-et-d-ia-agentique-dans-les-systemes-android-et-ios-h-f_paris",
            "/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/ANSSI_–_Agence_nationale_de_la_sécurité_des_systèmes_d’information_Stage_–_«_Étude_de_la_sécurité.md"
        )
    ]

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=browser_exe,
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"],
            viewport={"width": 1280, "height": 900}
        )

        while len(context.pages) > 1:
            await context.pages[-1].close()
        
        page = context.pages[0] if context.pages else await context.new_page()

        for company, title, url, cl_path in jobs:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT status FROM applications WHERE company = ? AND title LIKE ?", (company, f"%{title}%"))
            row = c.fetchone()
            conn.close()
            if row and row[0] == "applied":
                print(f"⏩ {company} ya figura como 'applied' en la BD. Saltando...", flush=True)
                continue

            await process_wttj_job(page, company, title, url, cl_path)

        print("\n🏁 ¡Pipeline WTTJ completado con éxito!", flush=True)
        await asyncio.sleep(5)
        await context.close()

if __name__ == "__main__":
    asyncio.run(main())
