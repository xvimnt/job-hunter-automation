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

def mark_applied(company, title):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE applications SET status = 'applied', applied_at = datetime('now') WHERE company = ? AND title = ?",
        (company, title)
    )
    conn.commit()
    conn.close()
    print(f"🎉 Enregistré en base comme appliqué: {company} - {title}")

async def wait_user_solve(page, prompt_text, validation_fn, max_wait=300):
    print(f"\n" + "="*60)
    print(f"🔔 [INTERVENTION UTILISATEUR] : {prompt_text}")
    print(f"👉 Regardez la fenêtre du navigateur ouverte.")
    print(f"👉 Résolvez le captcha, cloudflare ou connectez-vous si nécessaire.")
    print(f"👉 Le script vérifie la page toutes les 3 secondes (délai max: {max_wait}s)...")
    print("="*60 + "\n", flush=True)

    elapsed = 0
    while elapsed < max_wait:
        await asyncio.sleep(3)
        elapsed += 3
        try:
            if await validation_fn(page):
                print(f"✅ Détecté avec succès après {elapsed}s !")
                return True
        except Exception:
            pass
        if page.is_closed():
            print("⚠️ La fenêtre a été fermée.")
            return False
    print("⏱️ Timeout dépassé.")
    return False

async def apply_wavestone_agentic(context):
    url = "https://jobs.smartrecruiters.com/Wavestone1/744000151084744-stage-de-fin-d-etudes-consultant-e-agentic-genai-engineer-h-f-?sid=9fa97eed-f39f-400a-9fc4-128b3ed356c4"
    cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/Wavestone_Stage_de_fin_d'études_-_Consul.md")
    cl_text = cl_path.read_text() if cl_path.exists() else ""

    page = await context.new_page()
    print(f"\n--- [1/3] WAVESTONE: Stage Agentic & GenAI Engineer ---")
    print(f"Navigation vers SmartRecruiters: {url}")
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(2)

    # Check for DataDome or Cloudflare challenge
    async def is_ready(p):
        content = await p.content()
        return "Je suis intéressé(e)" in content or "I'm interested" in content or "apply" in p.url.lower()

    if not await is_ready(page):
        await wait_user_solve(page, "Débloquez la vérification SmartRecruiters/DataDome si affichée", is_ready)

    # Click Postuler / Je suis intéressé(e)
    try:
        apply_btn = page.locator("button:has-text('Je suis intéressé(e)'), a:has-text('Je suis intéressé(e)'), button:has-text(\"I'm interested\"), a:has-text(\"I'm interested\")").first
        if await apply_btn.count() > 0:
            await apply_btn.click()
            await asyncio.sleep(3)
    except Exception as e:
        print("Erreur clic postuler:", e)

    # Fill form fields if visible
    try:
        fn = page.locator("input[id*='first-name'], input[name*='firstName']").first
        if await fn.count() > 0 and await fn.is_visible():
            await fn.fill("Javier")
        ln = page.locator("input[id*='last-name'], input[name*='lastName']").first
        if await ln.count() > 0 and await ln.is_visible():
            await ln.fill("Monterroso")
        em = page.locator("input[id*='email'], input[name*='email']").first
        if await em.count() > 0 and await em.is_visible():
            await em.fill("jvmonteros98@gmail.com")
        ph = page.locator("input[id*='phone'], input[name*='phone'], input[type='tel']").first
        if await ph.count() > 0 and await ph.is_visible():
            await ph.fill("0753425809")

        # Resume upload
        file_inp = page.locator("input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print("CV attaché.")
            await asyncio.sleep(2)

        # Cover letter
        cl_box = page.locator("textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cl_text)
            print("Lettre de motivation insérée.")
    except Exception as e:
        print("Remplissage partiel SmartRecruiters:", e)

    # Wait for final submission confirmation
    async def is_confirmed(p):
        txt = (await p.content()).lower()
        return "merci" in txt or "thank you" in txt or "candidature a été" in txt or "application has been sent" in txt

    print("👉 Vous pouvez vérifier les champs et cliquer sur 'Envoyer' / 'Submit' dans la fenêtre.")
    submitted = await wait_user_solve(page, "Validez et confirmez l'envoi de la candidature sur SmartRecruiters", is_confirmed, max_wait=240)
    if submitted:
        mark_applied("Wavestone", "Stage de fin d'études - Consultant·e Agentic & GenAI Engineer (H/F)")
    await page.close()

async def apply_safran_agentic(context):
    url = "https://www.safran-group.com/fr/talents/Nos%20offres/offer/188949?OriginID=6&LCID=1036&offerReference=2026-188949"
    page = await context.new_page()
    print(f"\n--- [2/3] SAFRAN: Stage IA Agentique Banc d'essais ---")
    print(f"Navigation vers Safran: {url}")
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(2)

    async def is_safran_ready(p):
        content = await p.content()
        return "Postuler" in content or "apply" in p.url.lower()

    if not await is_safran_ready(page):
        await wait_user_solve(page, "Débloquez le captcha / Cloudflare de Safran si présent", is_safran_ready)

    # Click Postuler
    try:
        postuler_btn = page.locator("a:has-text('Postuler'), button:has-text('Postuler')").first
        if await postuler_btn.count() > 0:
            await postuler_btn.click()
            await asyncio.sleep(3)
    except Exception as e:
        print("Erreur clic postuler Safran:", e)

    async def is_safran_done(p):
        txt = (await p.content()).lower()
        return "confirm" in txt or "remercie" in txt or "enregistrée" in txt or "candidature" in txt

    print("👉 Connectez-vous ou complétez le formulaire Safran dans la fenêtre ouverte.")
    done = await wait_user_solve(page, "Finalisez la postulation Safran dans la fenêtre", is_safran_done, max_wait=240)
    if done:
        mark_applied("Safran", "Stage - IA agentique pour l'exploitation des données de banc d'essais moteur aéronautique F/H")
    await page.close()

async def apply_wttj_interactive(context):
    url = "https://www.welcometothejungle.com/fr/companies/isoft/jobs/stage-de-fin-d-etudes-ia-generative-agents-f-h_saint-aubin/apply"
    page = await context.new_page()
    print(f"\n--- [3/3] WELCOME TO THE JUNGLE: AdvanThink (ISoft) ---")
    print(f"Navigation vers WTTJ: {url}")
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(2)

    async def is_wttj_success(p):
        txt = (await p.content()).lower()
        return "candidature a bien été envoyée" in txt or "merci" in txt or "envoyée" in txt

    # If captcha / CloudFront block appears
    async def is_wttj_form_loaded(p):
        txt = await p.content()
        return "Envoyer ma candidature" in txt or "Prénom" in txt or "firstname" in txt

    if not await is_wttj_form_loaded(page):
        await wait_user_solve(page, "Résolvez la vérification CloudFront ou le blocage WTTJ dans la fenêtre", is_wttj_form_loaded)

    # Attach CV & fill info if empty
    try:
        cl_path = Path("/Users/xvimnt/.local/share/job-hunter-agent/cover_letters/AdvanThink_(ISoft)_Stage_de_fin_d’études_–_IA_gén.md")
        cl_text = cl_path.read_text() if cl_path.exists() else ""
        
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print("CV attaché sur WTTJ.")

        cl_box = page.locator("textarea[name='coverLetter'], textarea").first
        if await cl_box.count() > 0 and await cl_box.is_visible():
            await cl_box.fill(cl_text)
            print("Lettre insérée sur WTTJ.")

        # Click consent
        await page.evaluate("""() => {
            const c = document.querySelector("input[name='consent']");
            if (c) { c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); }
        }""")

        submit_btn = page.locator("button:has-text('Envoyer ma candidature')").first
        if await submit_btn.count() > 0 and await submit_btn.is_visible():
            await submit_btn.click()
            print("Bouton 'Envoyer ma candidature' cliqué.")
    except Exception as e:
        print("Erreur auto WTTJ:", e)

    done = await wait_user_solve(page, "Cliquez sur 'Envoyer ma candidature' si nécessaire et confirmez l'envoi", is_wttj_success, max_wait=200)
    if done:
        mark_applied("AdvanThink (ISoft)", "Stage de fin d’études – IA générative & Agents (F/H)")
    await page.close()

async def main():
    browser_exe = get_browser_path()
    print(f"Utilisation du navigateur: {browser_exe}")
    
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

        # 1. Wavestone (SmartRecruiters)
        try:
            await apply_wavestone_agentic(context)
        except Exception as e:
            print("Exception Wavestone:", e)

        # 2. Safran
        try:
            await apply_safran_agentic(context)
        except Exception as e:
            print("Exception Safran:", e)

        # 3. WTTJ (AdvanThink)
        try:
            await apply_wttj_interactive(context)
        except Exception as e:
            print("Exception WTTJ AdvanThink:", e)

        await browser.close()
        print("\n🏁 Session interactive terminée !")

if __name__ == "__main__":
    asyncio.run(main())
