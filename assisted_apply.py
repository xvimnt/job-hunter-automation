import asyncio
import os
import sys
from pathlib import Path
from playwright.async_api import async_playwright

CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")

def get_browser_path():
    if os.path.exists(BRAVE_PATH):
        return BRAVE_PATH
    if os.path.exists(CHROME_PATH):
        return CHROME_PATH
    return None

async def wait_for_user_or_condition(page, message, timeout_seconds=180, check_fn=None):
    print(f"\n=======================================================")
    print(f"👉 [ACTION REQUISE]: {message}")
    print(f"La fenêtre de navigation est ouverte.")
    print(f"Résolvez le Captcha / Cloudflare / Connexion dans le navigateur.")
    print(f"Le script attend jusqu'à {timeout_seconds} secondes ou détecte la résolution automatique...")
    print(f"=======================================================\n", flush=True)

    elapsed = 0
    while elapsed < timeout_seconds:
        await asyncio.sleep(3)
        elapsed += 3
        if check_fn:
            try:
                res = await check_fn(page)
                if res:
                    print(f"✅ Détection automatique réussie: {res}!")
                    return True
            except Exception:
                pass
        
        # Check if browser was closed by user
        if page.is_closed():
            print("⚠️ Page fermée.")
            return False

    print("⏱️ Temps d'attente écoulé.")
    return True

