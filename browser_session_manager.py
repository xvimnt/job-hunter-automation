import asyncio
import os
import sys
from pathlib import Path
from playwright.async_api import async_playwright

CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
USER_DATA_DIR = "/Users/xvimnt/.local/share/job-hunter-agent/browser_user_data"

def get_browser_path():
    if os.path.exists(BRAVE_PATH):
        return BRAVE_PATH
    if os.path.exists(CHROME_PATH):
        return CHROME_PATH
    return None

async def init_and_login():
    browser_exe = get_browser_path()
    print(f"Lanzando contexto persistente con perfil en: {USER_DATA_DIR}", flush=True)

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

        page = context.pages[0] if context.pages else await context.new_page()

        # 1. Iniciar sesión en LinkedIn
        print("\n--- Verificando sesión LinkedIn ---", flush=True)
        await page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
        await asyncio.sleep(2)

        if "login" in page.url.lower() or "checkpoint" in page.url.lower() or "authwall" in page.url.lower() or "signup" in page.url.lower():
            print("Iniciando sesión en LinkedIn...", flush=True)
            await page.goto("https://www.linkedin.com/login", wait_until="networkidle")
            try:
                await page.locator("#username").fill("jvmonteros98@gmail.com")
                await page.locator("#password").fill("PZ9YBT7!!zup4L")
                await page.locator("button[type='submit']").click()
                await page.wait_for_load_state("networkidle")
                await asyncio.sleep(4)
            except Exception as e:
                print(f"Error rellenando login LinkedIn: {e}", flush=True)

        if "feed" in page.url or "mynetwork" in page.url or "in" in page.url:
            print("✅ ¡LinkedIn autenticado y sesión guardada!", flush=True)
        else:
            print(f"👉 Por favor completa la verificación de LinkedIn si aparece en la ventana (URL actual: {page.url})", flush=True)
            # Wait for user if 2FA/captcha appears
            for _ in range(60):
                if "feed" in page.url or "mynetwork" in page.url or "jobs" in page.url:
                    print("✅ ¡LinkedIn autenticado!", flush=True)
                    break
                await asyncio.sleep(2)

        # 2. Iniciar sesión en Welcome to the Jungle
        print("\n--- Verificando sesión Welcome to the Jungle ---", flush=True)
        await page.goto("https://www.welcometothejungle.com/fr/jobs-matches", wait_until="domcontentloaded")
        await asyncio.sleep(2)

        if "signin" in page.url.lower() or "authenticate" in page.url.lower():
            print("Iniciando sesión en WTTJ...", flush=True)
            await page.goto("https://www.welcometothejungle.com/fr/signin", wait_until="networkidle")
            try:
                accept = page.locator('#axeptio_btn_acceptAll, button:has-text("Accepter")').first
                if await accept.count() > 0:
                    await accept.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            try:
                email_inp = page.locator('input[type="email"], input[name*="email"]').first
                pwd_inp = page.locator('input[type="password"]').first
                if await email_inp.count() > 0 and await pwd_inp.count() > 0:
                    await email_inp.fill("jvmonteros98@gmail.com")
                    await pwd_inp.fill("2t7y*1fi3VWPMz")
                    await page.locator('button[type="submit"], button:has-text("Se connecter")').first.click()
                    await page.wait_for_load_state("networkidle")
                    await asyncio.sleep(4)
            except Exception as e:
                print(f"Error login WTTJ: {e}", flush=True)

        if "jobs-matches" in page.url or "dashboard" in page.url or "profile" in page.url:
            print("✅ ¡Welcome to the Jungle autenticado y sesión guardada!", flush=True)
        else:
            for _ in range(30):
                if "jobs-matches" in page.url or "dashboard" in page.url:
                    print("✅ ¡WTTJ autenticado!", flush=True)
                    break
                await asyncio.sleep(2)

        print("\n💾 Sesiones de LinkedIn y WTTJ guardadas en browser_user_data.", flush=True)
        await context.close()

if __name__ == "__main__":
    asyncio.run(init_and_login())
