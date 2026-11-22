#!/usr/bin/env python3
"""
Pre-flight Session Guard for Weekly Job Hunter Automation.
Verifies active authenticated sessions across job boards (WTTJ, LinkedIn, Indeed)
and configured external ATS portals (CEA, Siemens, Dassault Systèmes, Société Générale)
in the single-tab persistent browser (browser_user_data).

If any required session has expired, notifies the user, opens the portal's login
URL in the persistent browser window, and waits until the user logs in and cookies
are cleanly saved before allowing the weekly automation to proceed.
"""

import argparse
import asyncio
import json
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple
from playwright.async_api import BrowserContext, Page, async_playwright

from unified_ats_orchestrator import load_saved_session_cookies
from wttj_form_autofill import USER_DATA_DIR, get_browser

BASE_DIR = Path("/Users/xvimnt/.local/share/job-hunter-agent")


@dataclass
class PortalCheck:
    key: str
    name: str
    check_url: str
    login_url: str
    backup_file: str
    cookie_domains: Tuple[str, ...]
    required: bool
    detector_name: str
    try_google_sso: bool = False


PORTALS: List[PortalCheck] = [
    PortalCheck(
        key="wttj",
        name="Welcome to the Jungle",
        check_url="https://www.welcometothejungle.com/fr/me/application-tracker",
        login_url="https://www.welcometothejungle.com/fr/authenticate/signin",
        backup_file="wttj_cookies_backup.json",
        cookie_domains=("welcometothejungle.com",),
        required=True,
        detector_name="wttj",
    ),
    PortalCheck(
        key="linkedin",
        name="LinkedIn",
        check_url="https://www.linkedin.com/feed/",
        login_url="https://www.linkedin.com/login",
        backup_file="linkedin_cookies_backup.json",
        cookie_domains=("linkedin.com",),
        required=True,
        detector_name="linkedin",
    ),
    PortalCheck(
        key="indeed",
        name="Indeed France",
        check_url="https://fr.indeed.com/myjobs",
        login_url="https://secure.indeed.com/auth",
        backup_file="indeed_cookies_backup.json",
        cookie_domains=("indeed.com",),
        required=True,
        detector_name="indeed",
    ),
    PortalCheck(
        key="cea",
        name="CEA (Emploi)",
        check_url="https://www.emploi.cea.fr/mon-compte/mon-espace.aspx",
        login_url="https://www.emploi.cea.fr/mon-compte/mon-espace.aspx",
        backup_file="cea_cookies_backup.json",
        cookie_domains=("cea.fr",),
        required=False,
        detector_name="cea",
    ),
    PortalCheck(
        key="siemens",
        name="Siemens Careers",
        check_url="https://jobs.siemens.com/en_US/externaljobs/Profile",
        login_url="https://jobs.siemens.com/en_US/externaljobs/Login",
        backup_file="siemens_cookies_backup.json",
        cookie_domains=("siemens.com",),
        required=False,
        detector_name="siemens",
    ),
    PortalCheck(
        key="3ds",
        name="Dassault Systèmes (3DS)",
        check_url="https://talentacquisition.3ds.com/careersection/ca/profile.ftl?lang=en",
        login_url="https://talentacquisition.3ds.com/careersection/ca/profile.ftl?lang=en",
        backup_file="dassault_3ds_cookies_backup.json",
        cookie_domains=("3ds.com",),
        required=False,
        detector_name="taleo",
        try_google_sso=True,
    ),
    PortalCheck(
        key="sg",
        name="Société Générale (Taleo)",
        check_url="https://socgen.taleo.net/careersection/sgcareers/profile.ftl?lang=fr-FR&src=CWS-1",
        login_url="https://socgen.taleo.net/careersection/sgcareers/profile.ftl?lang=fr-FR&src=CWS-1",
        backup_file="societegenerale_cookies_backup.json",
        cookie_domains=("taleo.net", "societegenerale.com"),
        required=False,
        detector_name="taleo",
        try_google_sso=True,
    ),
]

# Workday tenants auto-authenticate & persist cookies in headless mode via MyWorkdayJobsHandler (.env),
# so they are excluded from interactive weekly pre-flight unless --include-workday or --portals is passed.
WORKDAY_PORTALS: List[PortalCheck] = [
    PortalCheck(
        key="workday_abeille",
        name="Abeille Assurances (Workday)",
        check_url="https://abeilleassurances.wd103.myworkdayjobs.com/fr-FR/External/userHome",
        login_url="https://abeilleassurances.wd103.myworkdayjobs.com/fr-FR/External/login",
        backup_file="workday_abeilleassurances_cookies_backup.json",
        cookie_domains=("abeilleassurances.wd103.myworkdayjobs.com",),
        required=False,
        detector_name="workday",
    ),
    PortalCheck(
        key="workday_chanel",
        name="CHANEL (Workday)",
        check_url="https://cc.wd3.myworkdayjobs.com/en-US/ChanelCareers/userHome",
        login_url="https://cc.wd3.myworkdayjobs.com/en-US/ChanelCareers/login",
        backup_file="workday_chanel_cookies_backup.json",
        cookie_domains=("cc.wd3.myworkdayjobs.com",),
        required=False,
        detector_name="workday",
    ),
    PortalCheck(
        key="workday_renault",
        name="Renault Group (Workday)",
        check_url="https://alliancewd.wd3.myworkdayjobs.com/renault-group-careers/userHome",
        login_url="https://alliancewd.wd3.myworkdayjobs.com/renault-group-careers/login",
        backup_file="workday_renault_cookies_backup.json",
        cookie_domains=("alliancewd.wd3.myworkdayjobs.com",),
        required=False,
        detector_name="workday",
    ),
]


def notify_macos(title: str, message: str):
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                f'display notification {json.dumps(message)} with title {json.dumps(title)}',
            ],
            check=False,
            capture_output=True,
        )
    except Exception:
        pass


async def _has_visible_password(page: Page) -> bool:
    try:
        return await page.locator("input[type='password']:visible").count() > 0
    except Exception:
        return False


async def is_portal_authenticated(ctx: BrowserContext, page: Page, portal: PortalCheck) -> bool:
    try:
        cur_url = page.url.lower()
        body_txt = (await page.locator("body").inner_text()).lower()
        has_pw = await _has_visible_password(page)
        cookies = await ctx.cookies()
    except Exception:
        return False

    if has_pw:
        return False

    if portal.detector_name == "wttj":
        if "welcometothejungle.com" not in cur_url:
            return False
        if any(k in cur_url for k in ["/signin", "/authenticate/", "/login", "/signup"]):
            return False
        if any(k in body_txt for k in ["connectez-vous", "se connecter avec", "créer un compte"]):
            return False
        if "/me/" in cur_url:
            return True
        has_user_el = await page.locator("a[href*='/fr/me/'], a[href*='/en/me/'], [data-testid*='user-menu'], [data-testid*='profile']").count() > 0
        return has_user_el

    if portal.detector_name == "linkedin":
        li_at = [c for c in cookies if c.get("name") == "li_at" and c.get("value")]
        if not li_at:
            return False
        if any(k in cur_url for k in ["/login", "/authwall", "/uas/", "/checkpoint"]):
            return False
        return "linkedin.com" in cur_url

    if portal.detector_name == "indeed":
        if "secure.indeed.com" in cur_url or "/auth" in cur_url or "/login" in cur_url:
            return False
        if "indeed.com" not in cur_url:
            return False
        if any(k in body_txt for k in ["connectez-vous", "se connecter", "sign in to see", "create an account"]):
            # Still check if it's purely the logged-in header without a central login gate
            if not any(k in body_txt for k in ["mes emplois", "candidatures", "saved", "applied", "enregistrées"]):
                return False
            if await page.locator("a[href*='secure.indeed.com/auth']:visible, button:has-text('Connexion'):visible").count() > 0:
                return False
        return True

    if portal.detector_name == "cea":
        if "emploi.cea.fr" not in cur_url:
            return False
        if any(k in cur_url for k in ["connexion", "login", "authentification"]):
            return False
        return any(k in body_txt for k in ["déconnexion", "se déconnecter", "mes candidatures", "mon profil", "bienvenue"])

    if portal.detector_name == "siemens":
        if "jobs.siemens.com" not in cur_url or "login" in cur_url:
            return False
        has_logout = await page.locator("a[href*='Logout'], a[href*='LogOut'], a[href*='ResetPassword']").count() > 0
        return has_logout or any(k in body_txt for k in ["my profile", "my applications", "edit profile", "sign out"])

    if portal.detector_name == "taleo":
        parsed = urllib.parse.urlparse(cur_url)
        host = parsed.netloc.lower()
        path = parsed.path.lower()
        if host == "accounts.google.com" or "login.jsf" in path or "accessmanagement" in path:
            return False
        return any(k in body_txt for k in ["sign out", "déconnexion", "my jobpage", "mon espace candidat", "my account"])

    if portal.detector_name == "workday":
        if "myworkdayjobs.com" not in cur_url:
            return False
        if "/login" in cur_url or "/createaccount" in cur_url:
            return False
        if await page.locator("[data-automation-id='utilityButtonSignIn']:visible").count() > 0:
            return False
        has_account_el = (
            await page.locator(
                "[data-automation-id='utilityButtonAccount']:visible, "
                "[data-automation-id='utilityButtonAccountTasksMenu']:visible, "
                "#accountSettingsButton:visible, "
                "[data-automation-id='userHome'], "
                "[data-automation-id='candidateHome']"
            ).count()
            > 0
        )
        if has_account_el:
            return True
        if "/userhome" in cur_url and any(
            k in body_txt
            for k in (
                "mes candidatures",
                "my applications",
                "se déconnecter",
                "sign out",
                "accueil candidat",
                "candidate home",
            )
        ):
            return True
        return False

    return False


async def save_portal_cookies(ctx: BrowserContext, portal: PortalCheck) -> int:
    all_cookies = await ctx.cookies()
    filtered = [
        c for c in all_cookies
        if any(dom in (c.get("domain") or "").lower() for dom in portal.cookie_domains)
    ]
    out_path = BASE_DIR / portal.backup_file
    out_path.write_text(json.dumps(filtered, indent=2))
    return len(filtered)


async def check_single_portal(ctx: BrowserContext, page: Page, portal: PortalCheck) -> bool:
    try:
        await page.goto(portal.check_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(2.5)
        if portal.try_google_sso and "login.jsf" in page.url.lower():
            g_btn = page.locator("a:has-text('Google'), button:has-text('Google'), [id*='google' i], [title*='Google' i]").first
            if await g_btn.count() > 0 and await g_btn.is_visible():
                await g_btn.click()
                await asyncio.sleep(4.5)
        return await is_portal_authenticated(ctx, page, portal)
    except Exception as e:
        print(f"  ⚠️ Error verificando {portal.name}: {e}", flush=True)
        return False


async def wait_for_manual_login(ctx: BrowserContext, page: Page, portal: PortalCheck, timeout_sec: int) -> bool:
    print(f"\n🔐 [SESSION REQUIRED] {portal.name} requiere inicio de sesión.", flush=True)
    print(f"   Abriendo {portal.login_url} en browser_user_data...", flush=True)
    notify_macos(
        "Job Hunter — Inicio de sesión requerido",
        f"Inicia sesión en {portal.name} en la ventana de Brave abierta para continuar.",
    )
    try:
        if page.url.lower().split("?")[0] != portal.login_url.lower().split("?")[0]:
            await page.goto(portal.login_url, wait_until="domcontentloaded", timeout=35000)
    except Exception:
        pass

    steps = max(1, timeout_sec // 2)
    for _ in range(steps):
        await asyncio.sleep(2)
        if len(ctx.pages) > 1:
            newest = ctx.pages[-1]
            for old in ctx.pages[:-1]:
                if not old.is_closed():
                    await old.close()
            page = newest
        if page.is_closed():
            return False
        if await is_portal_authenticated(ctx, page, portal):
            await asyncio.sleep(2)
            cnt = await save_portal_cookies(ctx, portal)
            print(f"✅ [SESSION SAVED] {portal.name} autenticado ({cnt} cookies guardadas en {portal.backup_file}).", flush=True)
            return True

    print(f"❌ [TIMEOUT] No se completó el login en {portal.name} tras {timeout_sec}s.", flush=True)
    return False


async def run_guard(
    check_only: bool,
    strict_all: bool,
    timeout_sec: int,
    portals_filter: Optional[List[str]] = None,
    include_workday: bool = False,
) -> int:
    pool = PORTALS + WORKDAY_PORTALS if (include_workday or portals_filter) else PORTALS
    active_portals = pool
    if portals_filter:
        wanted = {k.strip().lower() for k in portals_filter if k.strip()}
        active_portals = [p for p in pool if p.key.lower() in wanted]
        if not active_portals:
            available = ", ".join(p.key for p in pool)
            raise ValueError(f"Ningún portal coincide con --portals={portals_filter}. Disponibles: {available}")

    browser_exe = get_browser()
    results = {}
    expired_portals: List[PortalCheck] = []
    base_args = ["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"]

    # Phase 1: Headless verification (never steals desktop focus)
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=browser_exe,
            headless=True,
            args=["--headless=new", *base_args],
            viewport={"width": 1280, "height": 900},
        )
        try:
            await load_saved_session_cookies(ctx)
            while len(ctx.pages) > 1:
                await ctx.pages[-1].close()
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()

            print("🔎 [PRE-FLIGHT] Verificando sesiones activas en segundo plano (headless)...", flush=True)
            for portal in active_portals:
                ok = await check_single_portal(ctx, page, portal)
                if ok:
                    cnt = await save_portal_cookies(ctx, portal)
                    print(f"  ✅ {portal.name}: ACTIVA ({cnt} cookies)", flush=True)
                    results[portal.key] = True
                else:
                    print(f"  ⚠️ {portal.name}: EXPIRADA / NO AUTENTICADA (url={page.url})", flush=True)
                    results[portal.key] = False
                    expired_portals.append(portal)
        finally:
            await ctx.close()

        # Phase 2: Open visible window ONLY for expired portals when interactive login is allowed
        if expired_portals and not check_only:
            ctx_vis = await p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                executable_path=browser_exe,
                headless=False,
                args=base_args,
                viewport={"width": 1280, "height": 900},
            )
            try:
                await load_saved_session_cookies(ctx_vis)
                while len(ctx_vis.pages) > 1:
                    await ctx_vis.pages[-1].close()
                page_vis = ctx_vis.pages[0] if ctx_vis.pages else await ctx_vis.new_page()

                for portal in expired_portals:
                    req_flag = portal.required or strict_all
                    wait_secs = timeout_sec if (req_flag or portals_filter) else min(timeout_sec, 180)
                    if not req_flag:
                        print(f"  ℹ️ {portal.name} es opcional (ATS); esperando hasta {wait_secs}s o continuando según config.", flush=True)
                    ok_after = await wait_for_manual_login(ctx_vis, page_vis, portal, wait_secs)
                    results[portal.key] = ok_after
                    if ctx_vis.pages:
                        page_vis = ctx_vis.pages[0]
                    if req_flag and not ok_after:
                        print(f"🛑 Abortando: sesión obligatoria '{portal.name}' no iniciada.", flush=True)
                        return 1
            finally:
                await ctx_vis.close()

    required_missing = [
        p.key for p in active_portals
        if (p.required or strict_all) and not results.get(p.key, False)
    ]
    if check_only:
        print(f"\n📋 Resumen Pre-Flight: {results}", flush=True)
        return 2 if required_missing else 0
    return 1 if required_missing else 0


def main():
    parser = argparse.ArgumentParser(description="Pre-flight session verifier for job portals and ATS.")
    parser.add_argument("--check-only", action="store_true", help="Check active sessions without waiting for manual login.")
    parser.add_argument("--strict-all", action="store_true", help="Require ALL portals (including external ATS) to be authenticated.")
    parser.add_argument("--timeout", type=int, default=600, help="Max seconds to wait per expired session (default: 600).")
    parser.add_argument("--portals", type=str, default="", help="Comma-separated list of portal keys to verify (e.g. workday_abeille).")
    parser.add_argument("--include-workday", action="store_true", help="Also verify Workday portals during pre-flight (skipped by default because MyWorkdayJobsHandler auto-authenticates via .env).")
    args = parser.parse_args()

    portals_filter = [k.strip() for k in args.portals.split(",") if k.strip()] if args.portals else None
    rc = asyncio.run(run_guard(args.check_only, args.strict_all, args.timeout, portals_filter, args.include_workday))
    sys.exit(rc)


if __name__ == "__main__":
    main()
