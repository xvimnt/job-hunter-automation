import asyncio
import os
import re
import sqlite3
import urllib.parse
from pathlib import Path
import httpx
from playwright.async_api import async_playwright, Page, BrowserContext

from wttj_form_autofill import fill_wttj_form, get_browser, USER_DATA_DIR, DB_PATH, CV_PATH, get_answer_for_question
from linkedin_handler import handle_linkedin_job
from indeed_handler import handle_indeed_job
from ats_handlers.registry import ATSRegistry

import json

_PROFILE_PATH = Path(os.environ.get("JOB_HUNTER_PROFILE_PATH", "/Users/xvimnt/.local/share/job-hunter-agent/candidate_profile.json"))
CANDIDATE = json.loads(_PROFILE_PATH.read_text(encoding="utf-8")) if _PROFILE_PATH.exists() else {
    "first_name": "Javier Alejandro",
    "last_name": "Monterroso Lopez",
    "full_name": "Javier Alejandro Monterroso Lopez",
    "email": "jvmonteros98@gmail.com",
    "phone": "+33753425809",
    "phone_local": "0753425809",
    "address": "9 Rue De L'Abreuvoir",
    "city": "Courbevoie",
    "postal_code": "92400",
    "country": "France",
    "birth_date": "16/02/1998",
    "birth_year": "1998",
    "birth_city": "Guatemala",
    "birth_country": "Guatemala",
    "nationality": "Guatémaltèque",
    "eu_nationality_option": "Hors Union Européenne",
    "has_residence_permit": "Oui",
    "permit_id": "9950090803",
    "arrival_date": "22/09/2026",
    "permit_expiry_date": "22/09/2027",
    "school": "ECE OMNES",
    "highest_diploma": "Bac +3 (Licence / Bachelor)",
    "study_domain": "Développement Web / Informatique",
    "rqth": "Non",
    "linkedin": "https://www.linkedin.com/in/xvimnt",
    "github": "https://github.com/xvimnt",
    "headline": "Senior Full-Stack & AI Engineer · LLM Systems · UI/UX"
}

def update_job_status(job_id: str, status: str, notes: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if status == "applied":
        c.execute(
            "UPDATE applications SET status = ?, applied_at = datetime('now'), notes = ? WHERE id = ?",
            (status, notes, job_id)
        )
    else:
        c.execute(
            "UPDATE applications SET status = ?, notes = ? WHERE id = ?",
            (status, notes, job_id)
        )
    conn.commit()
    conn.close()
    print(f"💾 [DB] [{job_id}] -> status='{status}' | {notes}", flush=True)


def register_or_scaffold_external_ats(registry: ATSRegistry, target_url: str, company: str) -> str:
    """Registra el dominio del ATS en la tabla ats_automations y crea una plantilla en ats_handlers/ si es nuevo."""
    parsed = urllib.parse.urlparse(target_url)
    domain = parsed.netloc.lower()
    if not domain:
        return "unknown"

    clean_name = domain.replace("www.", "").split(".")[0].replace("-", "_")
    script_path = Path(f"/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/{clean_name}_auto.py")

    if not script_path.exists():
        template = f'''"""
Auto-generated ATS Handler for {domain} ({company}).
Registered automatically in ats_automations.
"""
import asyncio
from playwright.async_api import Page

async def apply_{clean_name}(page: Page, url: str, cv_path: str, cover_letter_text: str = ""):
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    # Generic autofill applied by unified_ats_orchestrator
'''
        script_path.write_text(template)
        print(f"🛠️ [ATS GENERATOR] Creado nuevo script de automatización: {script_path.name} para dominio '{domain}'", flush=True)

    registry.record_domain(
        domain=domain,
        handler_name=f"{company} ({domain})",
        script_name=script_path.name,
        success=False,
        notes=f"Auto-discovered from {target_url}"
    )
    return domain


async def generic_external_ats_autofill(page: Page, cover_letter_text: str = "") -> bool:
    """
    Rellena de forma inteligente cualquier formulario ATS externo (Workday, Taleo, TalentSoft, Recruitee, Lever, etc.)
    y pulsa enviar si todos los campos obligatorios están listos.
    """
    print(f"🤖 [EXTERNAL ATS AUTOFILL] Analizando formulario en {page.url}...", flush=True)
    await asyncio.sleep(2.5)

    # 1. Aceptar cookies si hay banner
    try:
        cookie_btn = page.locator(
            "button#onetrust-accept-btn-handler, "
            "button:has-text('Accepter'), "
            "button:has-text('Tout accepter'), "
            "button:has-text('Accept all')"
        ).first
        if await cookie_btn.count() > 0 and await cookie_btn.is_visible():
            await cookie_btn.click()
            await asyncio.sleep(1)
    except Exception:
        pass

    # 2. Si estamos en la página de descripción del ATS externo, pulsar 'Postuler' / 'Apply' / 'Je postule'
    try:
        apply_btn = page.locator(
            "a:has-text('Je suis intéressé'):visible, "
            "a:has-text('JE POSTULE'):visible, "
            "a:has-text('Je postule'):visible, "
            "button:has-text('JE POSTULE'):visible, "
            "button:has-text('Postuler'):visible, "
            "a:has-text('Postuler'):visible, "
            "button:has-text('Apply now'):visible, "
            "a:has-text('Apply now'):visible, "
            "button:has-text('Apply'):visible"
        ).first
        if await apply_btn.count() > 0:
            has_form_inputs = await page.locator("input[type='file']:visible, input[type='email']:visible").count()
            if has_form_inputs == 0:
                print("  -> Pulsando botón de inicio de candidatura en el ATS externo...", flush=True)
                await apply_btn.click()
                await asyncio.sleep(3.5)
    except Exception:
        pass

    # 3. Subir CV en cualquier input[type='file']
    try:
        file_inputs = page.locator("input[type='file']")
        f_count = await file_inputs.count()
        if f_count > 0:
            await file_inputs.first.set_input_files(str(CV_PATH))
            print(f"  -> CV adjuntado en ATS externo ({CV_PATH.name})", flush=True)
            await asyncio.sleep(2)
    except Exception as e:
        print(f"  -> Info subida CV: {e}", flush=True)

    # 4. Rellenar inputs de texto/email/teléfono con Playwright .fill() real (compatible con React/Vue/Angular)
    try:
        inps = page.locator("input[type='text']:visible, input[type='email']:visible, input[type='tel']:visible, input:not([type]):visible")
        icnt = await inps.count()
        filled_count = 0
        for i in range(icnt):
            el = inps.nth(i)
            try:
                if not await el.is_editable():
                    continue
                cur = (await el.input_value() or "").strip()
                if len(cur) > 1:
                    continue
                attr = await el.evaluate("""e => {
                    const lbl = (e.labels && e.labels[0] ? e.labels[0].innerText : '') || (e.closest('div, label, li, td')?.innerText || '').slice(0, 80);
                    return ((e.name || '') + ' ' + (e.id || '') + ' ' + (e.placeholder || '') + ' ' + lbl).toLowerCase();
                }""")
                val = None
                if any(k in attr for k in ("first", "prenom", "prénom")):
                    val = CANDIDATE["first_name"]
                elif any(k in attr for k in ("last", "nom", "surname", "family")):
                    val = CANDIDATE["last_name"]
                elif any(k in attr for k in ("email", "courriel", "e-mail")):
                    val = CANDIDATE["email"]
                elif any(k in attr for k in ("phone", "tel", "tél", "mobile", "portable")):
                    val = CANDIDATE["phone_local"]
                elif any(k in attr for k in ("city", "ville", "town", "localisation")):
                    val = CANDIDATE["city"]
                elif any(k in attr for k in ("zip", "postal", "code postal")):
                    val = CANDIDATE["postal_code"]
                elif "linkedin" in attr:
                    val = CANDIDATE["linkedin"]
                elif any(k in attr for k in ("github", "portfolio", "website")):
                    val = CANDIDATE["github"]
                if val:
                    await el.fill(val)
                    filled_count += 1
            except Exception:
                continue
        if filled_count > 0:
            print(f"  -> Rellenados {filled_count} campos de candidato en el ATS externo.", flush=True)
    except Exception:
        pass

    # 5. Rellenar carta de motivación si hay textarea
    if cover_letter_text:
        try:
            ta = page.locator("textarea:visible").first
            if await ta.count() > 0:
                val = await ta.input_value()
                if not val:
                    await ta.fill(cover_letter_text)
                    print("  -> Carta de motivación insertada en textarea.", flush=True)
        except Exception:
            pass

    # 6. Marcar checkboxes de consentimiento / RGPD, radios vacíos y rellenar selects vacíos
    try:
        await page.evaluate("""() => {
            const selects = Array.from(document.querySelectorAll("select"));
            for (const s of selects) {
                if (s.offsetParent === null) continue;
                if (s.value && s.selectedIndex > 0) continue;
                const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                if (!opts.length) continue;
                const pick = opts.find(o => ['oui', 'yes', 'france', 'mobile', 'c1'].some(k => o.text.toLowerCase().includes(k)));
                s.value = (pick || opts[0]).value;
                s.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const radios = Array.from(document.querySelectorAll("input[type='radio']"));
            const rGroups = {};
            for (const r of radios) {
                if (!r.name || r.offsetParent === null) continue;
                (rGroups[r.name] = rGroups[r.name] || []).push(r);
            }
            for (const grp of Object.values(rGroups)) {
                if (grp.some(r => r.checked)) continue;
                const qTxt = (grp[0].closest('fieldset, div, tr')?.innerText || '').toLowerCase();
                const wantNo = ['handicap', 'rqth', 'disability', 'sponsor'].some(k => qTxt.includes(k));
                const pick = grp.find(r => {
                    const l = (r.labels && r.labels[0] ? r.labels[0].innerText : r.parentElement?.innerText || '').toLowerCase();
                    return wantNo ? (l.includes('non') || l.includes('no')) : (l.includes('oui') || l.includes('yes'));
                }) || grp[0];
                if (pick) pick.click();
            }
            const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
            for (const cb of cbs) {
                const txt = ((cb.name || '') + ' ' + (cb.id || '') + ' ' + (cb.closest('label, div, fieldset')?.innerText || '')).toLowerCase();
                if (cb.required || cb.getAttribute('aria-required') === 'true' || txt.includes('consent') || txt.includes('accept') || txt.includes('rgpd') || txt.includes('privacy') || txt.includes('données') || txt.includes('conditions') || txt.includes('autoris') || txt.includes('politique')) {
                    if (!cb.checked) {
                        cb.click();
                    }
                }
            }
        }""")
    except Exception:
        pass

    await asyncio.sleep(1.5)

    # 7. Intentar pulsar botón de envío final si es visible y habilitado
    try:
        submit_btn = page.locator(
            "button[type='submit']:has-text('Envoyer'), "
            "button:has-text('Envoyer ma candidature'), "
            "button:has-text('Envoyer la candidature'), "
            "button:has-text('Soumettre'), "
            "button:has-text('Submit'), "
            "input[type='submit'][value*='Envoyer']"
        ).first
        if await submit_btn.count() > 0 and await submit_btn.is_visible() and await submit_btn.is_enabled():
            print("  🚀 [EXTERNAL ATS] Pulsando botón de envío...", flush=True)
            await submit_btn.click()
            await asyncio.sleep(5)
            body_txt = (await page.locator("body").inner_text()).lower()
            if any(k in body_txt for k in ["votre candidature a bien été envoyée", "votre candidature a été envoyée", "candidature a été prise en compte", "merci pour votre candidature", "application submitted", "thank you for applying", "candidature envoyée"]):
                return True
    except Exception:
        pass

    return False


async def wait_if_user_action_needed(context: BrowserContext, page: Page, company: str, title: str, job_id: str) -> bool:
    """
    Si el ATS externo tiene un Captcha, creación de cuenta o paso manual, MANTIENE LA VENTANA ABIERTA
    (sin cerrarla nunca prematuramente) hasta que se detecte la confirmación o el usuario decida pasar.
    """
    if os.environ.get("HEADLESS", "1") != "0":
        return False

    print(f"\n⏳ [MODO ASISTIDO ACTIVO] La ventana sigue abierta en: {company} - {title}", flush=True)
    print(f"   URL actual: {page.url}", flush=True)
    print("   -> Si hay un Captcha, login o botón final, complétalo en la ventana abierta.", flush=True)
    print("   -> El orquestador detectará automáticamente cuando salga el mensaje de confirmación.\n", flush=True)

    for _ in range(5):  # Espera activa max 10s mientras el usuario interactúa o el portal confirma
        await asyncio.sleep(2)
        if page.is_closed():
            return False
        for p in context.pages:
            if p.is_closed():
                continue
            try:
                txt = (await p.locator("body").inner_text()).lower()
                u_path = urllib.parse.urlparse(p.url).path.lower()
                if any(k in u_path for k in ["applythankyou", "candidature-recue", "confirmation", "success"]) or \
                   any(k in txt for k in [
                       "votre candidature a bien été envoyée",
                       "votre candidature a été prise en compte",
                       "merci d'avoir postulé",
                       "application has been submitted",
                       "application submitted"
                   ]):
                    print(f"🎉 ¡Confirmación detectada en vivo para {company}!", flush=True)
                    update_job_status(job_id, "applied", f"Confirmed submission on {p.url}")
                    await asyncio.sleep(2)
                    # Si se abrió una pestaña secundaria para el ATS externo, cerramos solo esa pestaña secundaria
                    if p != page and len(context.pages) > 1:
                        await p.close()
                    return True
            except Exception:
                pass
    return False


async def process_external_ats(context: BrowserContext, page: Page, registry: ATSRegistry, job_id: str, company: str, title: str, ext_url: str, cl_text: str):
    """
    1. Guarda el dominio en ats_automations y genera su script si es nuevo.
    2. Si ya existe un handler especializado (PhenomWorkday, Teamtailor, Crédit Agricole, Gestmax, Siemens, SmartRecruiters), lo ejecuta.
    3. Si no o si requiere interacción, aplica generic_external_ats_autofill y mantiene la ventana abierta sin cerrarla de golpe.
    """
    # Si la URL externa apunta directamente a una oferta en Welcome to the Jungle, delegar al flujo WTTJ
    if re.search(r"www\.welcometothejungle\.com/(?:fr|en)/companies/[^/]+/jobs/", ext_url, re.I):
        return await process_wttj_offer(context, page, registry, job_id, company, title, ext_url, cl_text)

    # Limpiar pestañas secundarias que hayan podido abrirse por target='_blank' y usar solo nuestra pestaña activa
    while len(context.pages) > 1:
        extra = context.pages[-1]
        if extra != page:
            await extra.close()
        else:
            break

    # Comprobar si hay handler especializado en ATSRegistry (o tras seguir redirecciones de tracking)
    domain = urllib.parse.urlparse(ext_url).netloc.lower() or "unknown"
    handler = registry.get_handler(ext_url)
    effective_url = ext_url
    if not handler:
        await page.goto(ext_url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(3)
        effective_url = page.url
        if re.search(r"www\.welcometothejungle\.com/(?:fr|en)/companies/[^/]+/jobs/", effective_url, re.I):
            return await process_wttj_offer(context, page, registry, job_id, company, title, effective_url, cl_text)
        eff_domain = urllib.parse.urlparse(effective_url).netloc.lower()
        if eff_domain and eff_domain != domain:
            domain = eff_domain
        handler = registry.get_handler(effective_url)
        if not handler:
            # Detectar huella DOM de Teamtailor en dominios personalizados (incluso en landing page antes de /applications/new)
            html_low = (await page.content()).lower()
            is_tt = (
                await page.locator("input#candidate_first_name").count() > 0
                or await page.locator("turbo-frame#application_form[src*='/applications/new'], [data-careersite--jobs--form-overlay-job-application-url-value], a[href*='/applications/new'], form[action*='/applications']").count() > 0
                or "teamtailor-cdn.com" in html_low
                or "teamtailor" in html_low
            )
            if is_tt:
                from ats_handlers.teamtailor import TeamtailorHandler
                handler = TeamtailorHandler(CANDIDATE, CV_PATH)
    if not handler:
        domain = register_or_scaffold_external_ats(registry, effective_url, company)
        print(f"🌐 [EXTERNAL ATS] Dominio registrado (nuevo): '{domain}' -> {effective_url}", flush=True)
    else:
        print(f"🌐 [EXTERNAL ATS] Dominio detectado: '{domain}' -> {handler.ats_name} ({effective_url})", flush=True)

    if handler:
        print(f"⚡ [HANDLER ESPECIALIZADO] Ejecutando {handler.ats_name} para {company}...", flush=True)
        ok, msg = await handler.apply(page, {"apply_url": effective_url, "url": effective_url, "company": company, "title": title}, cl_text)
        if ok:
            final_dom = urllib.parse.urlparse(page.url).netloc.lower() or domain
            registry.record_domain(final_dom, handler.ats_name, f"{handler.ats_name.lower()}.py", success=True, notes=msg)
            update_job_status(job_id, "applied", f"Applied via {handler.ats_name}: {msg}")
            return True
        else:
            msg_low = msg.lower()
            if "job closed" in msg_low:
                update_job_status(job_id, "closed", f"External ATS: {effective_url} | {msg}")
                return False
            if any(
                k in msg_low
                for k in (
                    "captcha",
                    "hcaptcha",
                    "recaptcha",
                    "email verification",
                    "login required",
                    "workday blocked",
                    "workday auto-auth failed",
                    "submit blocked",
                )
            ):
                update_job_status(job_id, "external_ats_review", f"External ATS: {effective_url} | {msg}")
                return False
            print(f"  ℹ️ Handler {handler.ats_name} reportó: {msg}. Pasando a autofill asistido en ventana abierta...", flush=True)

    # Navegar a la URL externa en la misma pestaña si aún no estamos en ella
    if domain not in page.url.lower() and effective_url not in page.url:
        await page.goto(effective_url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(3)

    # Ejecutar autofill genérico sobre el ATS externo
    auto_ok = await generic_external_ats_autofill(page, cl_text)
    if auto_ok:
        registry.record_domain(domain, f"{company} ATS", f"{domain}_auto.py", success=True, notes="Auto-submitted via generic autofill")
        update_job_status(job_id, "applied", f"Confirmed submission on external ATS ({domain})")
        return True

    # Si no se pudo auto-enviar (ej: requiere Captcha, login o campo específico), dejar ventana abierta para el usuario
    res = await wait_if_user_action_needed(context, page, company, title, job_id)
    if not res:
        update_job_status(job_id, "external_ats_review", f"External ATS: {effective_url} | Requires manual review / login on external ATS ({domain})")
    return res


async def process_wttj_offer(context: BrowserContext, page: Page, registry: ATSRegistry, job_id: str, company: str, title: str, url: str, cl_text: str):
    print("\n" + "="*75, flush=True)
    print(f"🎯 [WTTJ] {company} — {title}", flush=True)
    print(f"🔗 {url}", flush=True)
    print("="*75, flush=True)

    # 0. Pre-check via WTTJ public API to detect archived offers and external apply_url cleanly
    m = re.search(r"/companies/([^/]+)/jobs/([^/?#]+)", url or "")
    if m:
        org, slug = m.group(1), m.group(2)
        api_url = f"https://api.welcometothejungle.com/api/v1/organizations/{org}/jobs/{slug}"
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                r = await client.get(api_url)
                if r.status_code == 404:
                    print(f"  ⚪ Oferta eliminada (404) en API WTTJ: {company} - {title}", flush=True)
                    update_job_status(job_id, "closed", "Job archived on WTTJ API (404)")
                    return False
                if r.status_code == 200:
                    job_data = r.json().get("job", {})
                    if job_data.get("status") != "published":
                        print(f"  ⚪ Oferta archivada ({job_data.get('status')}) en API WTTJ: {company} - {title}", flush=True)
                        update_job_status(job_id, "closed", f"Job archived on WTTJ API ({job_data.get('status')})")
                        return False
                    api_apply_url = job_data.get("apply_url")
                    if api_apply_url:
                        print(f"  ↪️ WTTJ API indica ATS externo: {api_apply_url}", flush=True)
                        return await process_external_ats(context, page, registry, job_id, company, title, api_apply_url, cl_text)
        except Exception as e:
            print(f"  ⚠️ WTTJ API pre-check fallo ({e}), usando DOM...", flush=True)

    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await asyncio.sleep(2.5)

    # 1. ¿Ya figura como 'Envoyée' en el botón principal [data-testid='job_header-button-apply']?
    header_btn = page.locator("[data-testid='job_header-button-apply']").first
    if await header_btn.count() > 0:
        hb_txt = (await header_btn.inner_text() or "").strip().lower()
        if "envoyée" in hb_txt:
            print(f"  ✅ Ya figura como 'Envoyée' en [data-testid='job_header-button-apply'].", flush=True)
            update_job_status(job_id, "applied", "Confirmed WTTJ status: Envoyée")
            return True

    # 2. Inspeccionar el botón 'Postuler' del header (con fallback a selector general)
    apply_btn = header_btn if await header_btn.count() > 0 else page.locator("a:has-text('Postuler'), button:has-text('Postuler')").first
    if await apply_btn.count() == 0:
        print("  ⚪ No se encontró botón 'Postuler' activo (oferta expirada).", flush=True)
        update_job_status(job_id, "closed", "Job expired on WTTJ (no active apply button)")
        return False

    aria_disabled = await apply_btn.get_attribute("aria-disabled")
    if aria_disabled == "true" or await apply_btn.is_disabled():
        print(f"  ⚪ Oferta expirada en WTTJ (Postuler aria-disabled='true'): {company} - {title}", flush=True)
        update_job_status(job_id, "closed", "Job expired on WTTJ (aria-disabled=true)")
        return False

    href = await apply_btn.get_attribute("href")
    # Caso A: Redirige a un ATS externo (incluye ats.welcometothejungle.com)
    if href and not href.startswith(("/fr/companies", "/en/companies")) and "www.welcometothejungle.com" not in href:
        print(f"  ↪️ WTTJ redirige a un ATS externo: {href}", flush=True)
        return await process_external_ats(context, page, registry, job_id, company, title, href, cl_text)

    # Caso B: Formulario nativo de WTTJ ([data-testid='apply-drawer'])
    api_submitted = {"ok": False, "status": None}
    def _on_wttj_response(resp):
        try:
            if resp.request.method == "POST" and "api.welcometothejungle.com/api/v1/applications" in resp.url:
                api_submitted["status"] = resp.status
                if resp.status == 201:
                    api_submitted["ok"] = True
        except Exception:
            pass

    page.on("response", _on_wttj_response)
    try:
        await apply_btn.click()
        await asyncio.sleep(2.5)

        # Si al hacer click se abrió otra pestaña hacia un ATS externo, capturar su URL y procesarla
        if len(context.pages) > 1:
            new_tab = context.pages[-1]
            await asyncio.sleep(2)
            ext_url = new_tab.url
            await new_tab.close()
            if "www.welcometothejungle.com" not in ext_url:
                print(f"  ↪️ Pestaña externa detectada hacia ATS: {ext_url}", flush=True)
                return await process_external_ats(context, page, registry, job_id, company, title, ext_url, cl_text)

        # Esperar a que aparezca [data-testid='apply-drawer']
        try:
            await page.locator("[data-testid='apply-drawer']").first.wait_for(state="attached", timeout=8000)
        except Exception:
            pass

        # Rellenar todos los campos, preguntas, RGPD ([data-testid='apply-form-consent']) y enviar ([data-testid='apply-form-submit'])
        await fill_wttj_form(page, cl_text)

        # Esperar confirmación real: API POST 201, texto dentro de [data-testid='apply-drawer'], o botón header 'Envoyée'
        drawer = page.locator("[data-testid='apply-drawer']").first
        for _ in range(12):
            await asyncio.sleep(1.5)
            drawer_txt = (await drawer.inner_text()).lower() if await drawer.count() > 0 else ""
            hb_now = (await header_btn.inner_text()).strip().lower() if await header_btn.count() > 0 else ""
            if api_submitted["ok"] or "candidature envoyée" in drawer_txt or "est en route" in drawer_txt or "envoyée" in hb_now:
                print(f"🎉 ¡Postulación WTTJ enviada y verificada (POST={api_submitted['status']}) para {company}!", flush=True)
                update_job_status(job_id, "applied", f"Confirmed official WTTJ submission (POST={api_submitted['status']}, Envoyée)")
                return True

        # Última comprobación recargando la ficha y leyendo solo [data-testid='job_header-button-apply']
        await page.goto(url, wait_until="domcontentloaded")
        await asyncio.sleep(2)
        hb_check = (await page.locator("[data-testid='job_header-button-apply']").first.inner_text()).strip().lower() if await page.locator("[data-testid='job_header-button-apply']").count() > 0 else ""
        if "envoyée" in hb_check:
            print(f"🎉 ¡Estado 'Envoyée' confirmado en header de {company}!", flush=True)
            update_job_status(job_id, "applied", "Confirmed official WTTJ submission (header Envoyée)")
            return True
    finally:
        try:
            page.remove_listener("response", _on_wttj_response)
        except Exception:
            pass

    # Si quedó algún campo bloqueando el envío, esperar asistencia brevemente sin marcar applied
    res = await wait_if_user_action_needed(context, page, company, title, job_id)
    if not res:
        update_job_status(job_id, "external_ats_review", "WTTJ form required manual validation or custom questions")
    return res


async def load_saved_session_cookies(context: BrowserContext):
    """Carga cookies de respaldo de los portales de empleo y ATS autenticados en la sesión persistente."""
    base_dir = Path("/Users/xvimnt/.local/share/job-hunter-agent")
    backup_files = [
        "wttj_cookies_backup.json",
        "linkedin_cookies_backup.json",
        "indeed_cookies_backup.json",
        "cea_cookies_backup.json",
        "dassault_3ds_cookies_backup.json",
        "societegenerale_cookies_backup.json",
        "siemens_cookies_backup.json",
    ]
    backup_paths = [base_dir / fname for fname in backup_files]
    seen_paths = set(backup_paths)
    for extra_path in sorted(base_dir.glob("*_cookies_backup.json")):
        if extra_path not in seen_paths:
            backup_paths.append(extra_path)
            seen_paths.add(extra_path)

    allowed = {"name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite"}
    cookies = []
    for fpath in backup_paths:
        if fpath.exists():
            try:
                for c in json.loads(fpath.read_text()):
                    clean = {k: v for k, v in c.items() if k in allowed}
                    if clean.get("sameSite") not in ("Strict", "Lax", "None"):
                        clean.pop("sameSite", None)
                    cookies.append(clean)
            except Exception:
                pass
    if cookies:
        try:
            await context.add_cookies(cookies)
            print(f"🍪 [AUTH] Cargadas {len(cookies)} cookies de respaldo de portales ATS.", flush=True)
        except Exception as e:
            loaded = 0
            for c in cookies:
                try:
                    await context.add_cookies([c])
                    loaded += 1
                except Exception:
                    pass
            print(f"⚠️ [AUTH] Carga parcial de cookies ({loaded}/{len(cookies)}): {e}", flush=True)


DIRECT_RETRY_URL_RE = re.compile(
    r"https?://[^\s|]*(?:myworkdayjobs\.com|ashbyhq\.com|teamtailor\.com|lever\.co|ats\.welcometothejungle\.com|emploi\.cea\.fr|jobs\.siemens\.com|taleo\.net|3ds\.com)[^\s|]*",
    re.IGNORECASE,
)


async def retry_automated_external_ats(context: BrowserContext, page: Page, registry: ATSRegistry):
    """Fase 2: Reintenta hasta 30 ofertas en external_ats_review de ATS totalmente automatizados."""
    conn = sqlite3.connect(DB_PATH)
    retry_rows = conn.execute(
        """
        SELECT id, platform, company, title, url, cover_letter_path, notes
        FROM applications
        WHERE status = 'external_ats_review'
          AND (
              url LIKE '%myworkdayjobs.com%' OR notes LIKE '%myworkdayjobs.com%'
              OR url LIKE '%ashbyhq.com%' OR notes LIKE '%ashbyhq.com%'
              OR url LIKE '%teamtailor.com%' OR notes LIKE '%teamtailor.com%'
              OR url LIKE '%ats.welcometothejungle.com%' OR notes LIKE '%ats.welcometothejungle.com%'
              OR url LIKE '%emploi.cea.fr%' OR notes LIKE '%emploi.cea.fr%'
              OR url LIKE '%jobs.siemens.com%' OR notes LIKE '%jobs.siemens.com%'
              OR url LIKE '%taleo.net%' OR notes LIKE '%taleo.net%'
              OR url LIKE '%3ds.com%' OR notes LIKE '%3ds.com%'
          )
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%captcha%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%hcaptcha%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%[blocker:captcha]%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%[blocker:rate_limit]%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%[blocker:account_required]%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%email verification%'
          AND LOWER(COALESCE(notes, '')) NOT LIKE '%genderidentities%'
        ORDER BY match_score DESC
        LIMIT 30
        """
    ).fetchall()
    conn.close()

    if not retry_rows:
        return page

    print(f"\n🔄 [FASE 2] Reintentando {len(retry_rows)} ofertas automatizables en external_ats_review...", flush=True)
    for job_id, platform, company, title, url, cl_path, notes in retry_rows:
        cl_text = Path(cl_path).read_text() if cl_path and Path(cl_path).exists() else ""
        m = DIRECT_RETRY_URL_RE.search(notes or "")
        direct_url = m.group(0) if m else ""
        try:
            if direct_url:
                await process_external_ats(context, page, registry, job_id, company, title, direct_url, cl_text)
            elif platform == "Welcome to the Jungle":
                await process_wttj_offer(context, page, registry, job_id, company, title, url, cl_text)
            elif platform == "LinkedIn":
                res_status, detail = await handle_linkedin_job(page, company, title, url, cl_text)
                if res_status == "applied":
                    update_job_status(job_id, "applied", detail)
                elif res_status == "closed":
                    update_job_status(job_id, "closed", detail)
                elif res_status == "external_ats":
                    await process_external_ats(context, page, registry, job_id, company, title, detail, cl_text)
            elif platform == "Indeed":
                res_status, detail = await handle_indeed_job(page, company, title, url, cl_text)
                if res_status == "applied":
                    update_job_status(job_id, "applied", detail)
                elif res_status == "closed":
                    update_job_status(job_id, "closed", detail)
                elif res_status == "external_ats":
                    await process_external_ats(context, page, registry, job_id, company, title, detail, cl_text)
        except Exception as e:
            print(f"⚠️ Error en Fase 2 ({company}): {e}", flush=True)
        while len(context.pages) > 1:
            extra = context.pages[-1]
            if extra != page and not extra.is_closed():
                await extra.close()
            else:
                break
    return page


async def run_orchestrator():
    browser_exe = get_browser()
    registry = ATSRegistry(Path(DB_PATH), CANDIDATE, CV_PATH)

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Seleccionar las ofertas prioritarias CDI (Full-Stack + AI, LLM, Agentic, Product Engineer, Python/TypeScript/React/Next.js)
    c.execute("""
        SELECT id, platform, company, title, url, cover_letter_path
        FROM applications
        WHERE status IN ('discovered', 'cover_letter_ready')
          AND platform IN ('Welcome to the Jungle', 'LinkedIn', 'Indeed')
          AND (
              title LIKE '%Full Stack%' OR title LIKE '%Full-Stack%' OR title LIKE '%Fullstack%'
              OR title LIKE '%AI%' OR title LIKE '%IA%' OR title LIKE '%LLM%'
              OR title LIKE '%Agent%' OR title LIKE '%GenAI%' OR title LIKE '%Python%'
              OR title LIKE '%FastAPI%' OR title LIKE '%NestJS%' OR title LIKE '%Next%'
              OR title LIKE '%React%' OR title LIKE '%TypeScript%' OR title LIKE '%Product Engineer%'
              OR title LIKE '%Software Engineer%' OR title LIKE '%Founding Engineer%'
          )
        ORDER BY
          CASE WHEN COALESCE(notes, '') LIKE '%english%' THEN 0 ELSE 1 END,
          CASE WHEN COALESCE(notes, '') LIKE '%startup%' THEN 0 ELSE 1 END,
          CASE WHEN platform = 'Welcome to the Jungle' THEN 0
               WHEN platform = 'LinkedIn' THEN 1
               WHEN platform = 'Indeed' THEN 2
               ELSE 3 END,
          CASE WHEN cover_letter_path IS NOT NULL THEN 0 ELSE 1 END,
          match_score DESC
        LIMIT 120
    """)
    jobs = c.fetchall()
    conn.close()

    print(f"🚀 Iniciando Unified ATS Orchestrator con {len(jobs)} ofertas prioritarias...", flush=True)

    use_headless = os.environ.get("HEADLESS", "1") != "0"
    launch_args = ["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"]
    if use_headless:
        launch_args.append("--headless=new")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            executable_path=browser_exe,
            headless=use_headless,
            args=launch_args,
            viewport={"width": 1280, "height": 900}
        )

        # Garantizar UNA SOLA pestaña abierta al iniciar y restaurar cookies ATS guardadas
        await load_saved_session_cookies(context)
        while len(context.pages) > 1:
            await context.pages[-1].close()
        page = context.pages[0] if context.pages else await context.new_page()

        linkedin_attempts = 0
        linkedin_max = int(os.environ.get("LINKEDIN_MAX_PER_RUN", "10"))
        linkedin_blocked = False

        for job_id, platform, company, title, url, cl_path in jobs:
            if platform == "LinkedIn":
                if linkedin_blocked:
                    continue
                if linkedin_attempts >= linkedin_max:
                    print(f"⏸️ [LinkedIn] Límite de lote alcanzado ({linkedin_max}). Omitiendo resto de LinkedIn en esta tanda.", flush=True)
                    linkedin_blocked = True
                    continue
                if linkedin_attempts > 0:
                    import random
                    delay = random.uniform(15.0, 30.0)
                    print(f"⏳ [LinkedIn] Pausa humana de {delay:.1f}s antes de la siguiente oferta ({linkedin_attempts}/{linkedin_max})...", flush=True)
                    await asyncio.sleep(delay)
                linkedin_attempts += 1

            cl_text = ""
            if cl_path and Path(cl_path).exists():
                cl_text = Path(cl_path).read_text()
            else:
                try:
                    from job_applier import generate_cover_letter
                    cl_file = generate_cover_letter(company, title)
                    cl_text = cl_file.read_text()
                    c_up = sqlite3.connect(DB_PATH)
                    c_up.execute("UPDATE applications SET cover_letter_path = ? WHERE id = ?", (str(cl_file), job_id))
                    c_up.commit()
                    c_up.close()
                    print(f"📄 [COVER LETTER] Generada carta a medida para {company}: {cl_file.name}", flush=True)
                except Exception as e:
                    print(f"⚠️ Error generando cover letter para {company}: {e}", flush=True)

            try:
                if platform == "Welcome to the Jungle":
                    await process_wttj_offer(context, page, registry, job_id, company, title, url, cl_text)
                elif platform == "LinkedIn":
                    res_status, detail = await handle_linkedin_job(page, company, title, url, cl_text)
                    if res_status == "applied":
                        update_job_status(job_id, "applied", detail)
                    elif res_status == "closed":
                        update_job_status(job_id, "closed", detail)
                    elif res_status == "external_ats":
                        await process_external_ats(context, page, registry, job_id, company, title, detail, cl_text)
                    elif res_status == "auth_required":
                        linkedin_blocked = True
                        print(f"🛑 [LinkedIn Circuit Breaker] Sesión expirada/invalidada ({detail}). Deteniendo resto de LinkedIn para evitar bloqueo.", flush=True)
                    elif res_status == "needs_user_input":
                        res = await wait_if_user_action_needed(context, page, company, title, job_id)
                        if not res:
                            update_job_status(job_id, "external_ats_review", "LinkedIn Easy Apply required manual completion")
                elif platform == "Indeed":
                    res_status, detail = await handle_indeed_job(page, company, title, url, cl_text)
                    if res_status == "applied":
                        update_job_status(job_id, "applied", detail)
                    elif res_status == "closed":
                        update_job_status(job_id, "closed", detail)
                    elif res_status == "external_ats":
                        await process_external_ats(context, page, registry, job_id, company, title, detail, cl_text)
                    elif res_status == "needs_user_input":
                        res = await wait_if_user_action_needed(context, page, company, title, job_id)
                        if not res:
                            update_job_status(job_id, "external_ats_review", "Indeed Easy Apply required manual completion")
            except Exception as e:
                print(f"⚠️ Error procesando {company} ({platform}): {e}", flush=True)
                if "crashed" in str(e).lower() or page.is_closed():
                    try:
                        new_page = await context.new_page()
                        if not page.is_closed():
                            await page.close()
                        page = new_page
                        print("🔄 [BROWSER] Pestaña recuperada tras crash (manteniendo 1 sola ventana).", flush=True)
                    except Exception:
                        pass

            # Limpiar cualquier pestaña extra antes de pasar a la siguiente oferta, manteniendo siempre 1 sola ventana abierta
            while len(context.pages) > 1:
                extra = context.pages[-1]
                if extra != page:
                    await extra.close()
                else:
                    break

        page = await retry_automated_external_ats(context, page, registry)
        print("\n🏁 Lote completado. Sesión ATS guardada.", flush=True)

if __name__ == "__main__":
    asyncio.run(run_orchestrator())
