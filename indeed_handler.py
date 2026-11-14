"""
Indeed Job Application Handler for Javier Alejandro Monterroso Lopez.
Supports:
1. Native Indeed SmartApply ("Postuler maintenant" / Candidature simple).
   - Handles multi-step SmartApply wizard (CV selection, nationality/titre de séjour,
     conditional dates, custom combobox dropdowns, school "Laquelle ?" -> ECE OMNES, etc.).
   - Always clicks strictly visible, non-zero bounding box buttons.
   - Reviews and submits the application with official confirmation verification.
2. External ATS redirects ("Continuer pour postuler"):
   - Follows redirect URL safely.
   - Registers ATS domain in ats_automations via orchestrator.
3. Closed / already-applied job detection.
"""

import asyncio
import json
import urllib.parse
from pathlib import Path
from typing import Tuple, Optional
from playwright.async_api import Page

from wttj_form_autofill import CV_PATH, DB_PATH, get_answer_for_question

PROFILE_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/candidate_profile.json")
CANDIDATE = json.loads(PROFILE_PATH.read_text(encoding="utf-8")) if PROFILE_PATH.exists() else {
    "first_name": "Javier Alejandro",
    "last_name": "Monterroso Lopez",
    "full_name": "Javier Alejandro Monterroso Lopez",
    "email": "jvmonteros98@gmail.com",
    "phone": "+33753425809",
    "phone_local": "0753425809",
    "address": "9 Rue De L'Abreuvoir",
    "postal_code": "92400",
    "city": "Courbevoie",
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
    "headline": "Ingénieur IA & Logiciel (ECE OMNES / Bac+3)"
}


async def click_visible_button(page: Page, selector: str) -> Optional[str]:
    """
    Iterates over matching elements and clicks the first one that is actually
    visible and has a positive bounding box height (ignoring hidden step buttons).
    Returns the clicked button text or None.
    """
    try:
        buttons = await page.locator(selector).all()
        for btn in buttons:
            try:
                if await btn.is_visible() and await btn.is_enabled():
                    box = await btn.bounding_box()
                    if box and box.get("height", 0) > 0 and box.get("width", 0) > 0:
                        txt = (await btn.inner_text()).strip()
                        await btn.scroll_into_view_if_needed()
                        await btn.click()
                        return txt or "clicked"
            except Exception:
                continue
    except Exception:
        pass
    return None


async def _ensure_radio_label(fieldset, label_patterns) -> bool:
    """Clicks the matching radio option label inside a fieldset if not already checked."""
    for pat in label_patterns:
        lbl = fieldset.locator(f"label:has-text('{pat}')").first
        if await lbl.count() > 0 and await lbl.is_visible():
            try:
                # Check linked radio if possible to avoid redundant toggles
                for_id = await lbl.get_attribute("for")
                if for_id:
                    radio = fieldset.locator(f"input[type='radio'][id='{for_id}']").first
                    if await radio.count() > 0 and await radio.is_checked():
                        return True
                else:
                    radio = lbl.locator("input[type='radio']").first
                    if await radio.count() > 0 and await radio.is_checked():
                        return True
                await lbl.scroll_into_view_if_needed()
                await lbl.click()
                return True
            except Exception:
                try:
                    await lbl.click(force=True)
                    return True
                except Exception:
                    continue
    return False


async def _fill_fieldset_radios(page: Page):
    """Pass 1: Resolves all visible fieldset radio groups, running two waves for conditional fields."""
    for _wave in range(2):
        changed_any = False
        try:
            fieldsets = await page.locator("fieldset").all()
            for fs in fieldsets:
                if not await fs.is_visible():
                    continue
                legend_el = fs.locator("legend").first
                if await legend_el.count() > 0:
                    legend = (await legend_el.inner_text()).strip().lower()
                else:
                    legend = (await fs.inner_text()).strip().lower()

                if "nationalité" in legend or "nationalite" in legend:
                    ok = await _ensure_radio_label(
                        fs,
                        [
                            CANDIDATE["eu_nationality_option"],
                            "Hors Union Européenne",
                            "Guatémaltèque",
                            "Autre",
                            "Hors",
                        ],
                    )
                    if ok:
                        changed_any = True
                        await asyncio.sleep(0.6)
                elif "titre de séjour" in legend or "autorisation de travail" in legend:
                    if await _ensure_radio_label(fs, ["Oui"]):
                        changed_any = True
                        await asyncio.sleep(0.6)
                elif "diplôme" in legend or "diplome" in legend:
                    if await _ensure_radio_label(fs, ["Oui"]):
                        changed_any = True
                        await asyncio.sleep(0.4)
                elif "école" in legend or "ecole" in legend or "inscrit" in legend:
                    if await _ensure_radio_label(fs, ["Oui"]):
                        changed_any = True
                        await asyncio.sleep(0.6)
                elif "rqth" in legend or "handicap" in legend:
                    if await _ensure_radio_label(fs, ["Non"]):
                        changed_any = True
                        await asyncio.sleep(0.4)
                elif "permis" in legend:
                    if await _ensure_radio_label(fs, ["Non"]):
                        changed_any = True
                        await asyncio.sleep(0.4)
        except Exception as e:
            print(f"    Erreur sélection radios SmartApply: {e}", flush=True)
        if not changed_any:
            break


async def _get_element_question_label(el) -> str:
    """Extracts question/label text around an input, textarea, select, or combobox."""
    return await el.evaluate("""el => {
        const parts = [];
        if (el.labels && el.labels[0]) parts.push(el.labels[0].innerText);
        if (el.id) {
            const explicitLbl = document.querySelector("label[for='" + CSS.escape(el.id) + "']");
            if (explicitLbl) parts.push(explicitLbl.innerText);
        }
        const closestLbl = el.closest('label');
        if (closestLbl) parts.push(closestLbl.innerText);
        if (el.getAttribute('aria-label')) parts.push(el.getAttribute('aria-label'));
        if (el.placeholder) parts.push(el.placeholder);
        if (el.name) parts.push(el.name);
        if (el.id) parts.push(el.id);

        // Walk up up to 4 ancestors to find the question container holding '?' or '*'
        let cur = el.parentElement;
        for (let depth = 0; depth < 4 && cur && cur !== document.body; depth++) {
            const txt = (cur.innerText || '').trim();
            if (txt && txt.length < 350 && (txt.includes('?') || txt.includes('*') || txt.toLowerCase().includes('laquelle'))) {
                parts.push(txt);
                break;
            }
            cur = cur.parentElement;
        }
        return parts.join(' ').toLowerCase();
    }""")


async def _fill_custom_dropdowns(page: Page):
    """Pass 2: Handles custom Indeed comboboxes (and native selects if present)."""
    # 2A. Native <select> fallback if any
    try:
        selects = await page.locator("select").all()
        for sel in selects:
            if not await sel.is_visible():
                continue
            label = await _get_element_question_label(sel)
            opts = await sel.evaluate("s => Array.from(s.options).map(o => ({v: o.value, t: o.text.trim()}))")
            chosen_val = None
            if "diplôme" in label or "diplome" in label or "niveau" in label:
                for kw in ["bac +3", "bac+3", "licence", "bachelor"]:
                    m = next((o["v"] for o in opts if kw in o["t"].lower()), None)
                    if m:
                        chosen_val = m
                        break
            elif "domaine" in label or "formation" in label:
                for kw in ["développement web / informatique", "informatique", "marketing, communication et ia", "digital"]:
                    m = next((o["v"] for o in opts if kw in o["t"].lower()), None)
                    if m:
                        chosen_val = m
                        break
            if not chosen_val and len(opts) > 1:
                chosen_val = next((o["v"] for o in opts if o["v"] and "sélectionnez" not in o["t"].lower()), opts[0]["v"])
            if chosen_val:
                await sel.select_option(value=chosen_val)
                await asyncio.sleep(0.5)
    except Exception:
        pass

    # 2B. Custom Indeed comboboxes / single-select buttons
    try:
        combos = await page.locator("button[id*='single-select-question'], [role='combobox']").all()
        for cb in combos:
            if not await cb.is_visible():
                continue
            curr_text = (await cb.inner_text()).strip().lower()
            if "sélectionnez une option" not in curr_text and "select an option" not in curr_text and curr_text:
                continue

            label = await _get_element_question_label(cb)
            await cb.scroll_into_view_if_needed()
            await cb.click()
            await asyncio.sleep(0.8)

            option_selected = False
            if "diplôme" in label or "diplome" in label or "niveau" in label:
                for pat in ["Bac +3", "Bac+3", "Licence", "Bachelor"]:
                    opt = page.locator(f"[role='option']:visible:has-text('{pat}')").first
                    if await opt.count() > 0:
                        await opt.click()
                        option_selected = True
                        break
            elif "domaine" in label or "formation" in label:
                for pat in ["Développement Web / Informatique", "Informatique", "Marketing, Communication et IA"]:
                    opt = page.locator(f"[role='option']:visible:has-text('{pat}')").first
                    if await opt.count() > 0:
                        await opt.click()
                        option_selected = True
                        break

            if not option_selected:
                first_opt = page.locator("[role='listbox']:visible [role='option']:visible, [role='option']:visible").first
                if await first_opt.count() > 0:
                    await first_opt.click()
                    option_selected = True

            if option_selected:
                await asyncio.sleep(0.6)
            else:
                # Close dropdown cleanly if nothing matched
                await page.keyboard.press("Escape")
                await asyncio.sleep(0.3)
    except Exception as e:
        print(f"    Erreur listes déroulantes SmartApply: {e}", flush=True)


async def _fill_text_inputs(page: Page, cover_letter_text: str = ""):
    """Pass 3: Fills visible text, date, number inputs and textareas via locator.fill()."""
    try:
        inputs = await page.locator("input:visible, textarea:visible").all()
        for inp in inputs:
            if not await inp.is_visible():
                continue
            inp_type = (await inp.get_attribute("type") or "text").lower()
            if inp_type in ["radio", "checkbox", "file", "submit", "button", "hidden"]:
                continue
            inp_name = (await inp.get_attribute("name") or "").lower()
            inp_id = (await inp.get_attribute("id") or "").lower()
            if "recaptcha" in inp_name or "recaptcha" in inp_id:
                continue

            curr_val = (await inp.input_value() or "").strip()
            placeholder = (await inp.get_attribute("placeholder") or "").strip()
            label = await _get_element_question_label(inp)

            # Determine expected verified answer & whether to overwrite pre-filled values
            target_val = None
            force_overwrite = False

            if "naissance" in label or "birth" in label or "né(e)" in label:
                target_val = CANDIDATE["birth_date"]
                force_overwrite = True
            elif "postal" in label or "zip" in label:
                target_val = CANDIDATE["postal_code"]
                force_overwrite = True
            elif "fin de validité" in label or "validité" in label:
                target_val = CANDIDATE["permit_expiry_date"]
                force_overwrite = True
            elif "arrivée" in label or "arrivee" in label:
                target_val = CANDIDATE["arrival_date"]
                force_overwrite = True
            elif any(k in label for k in ["laquelle", "quelle école", "quelle ecole", "établissement", "etablissement", "school", "université"]):
                target_val = CANDIDATE["school"]
                force_overwrite = True
            elif "nationalité" in label or "nationality" in label:
                target_val = CANDIDATE["nationality"]
                force_overwrite = True
            elif "ville" in label or "city" in label or "commune" in label or "location" in label:
                target_val = CANDIDATE["city"]
                force_overwrite = True
            elif "adresse" in label or "address" in label:
                target_val = CANDIDATE["address"]
                force_overwrite = True
            elif "prénom" in label or "prenom" in label or "first" in label:
                target_val = CANDIDATE["first_name"]
                force_overwrite = True
            elif "nom" in label and not any(x in label for x in ["prénom", "prenom", "full", "école", "ecole", "domaine", "entreprise", "société"]):
                target_val = CANDIDATE["last_name"]
                force_overwrite = True
            elif "téléphone" in label or "phone" in label or "mobile" in label:
                target_val = CANDIDATE["phone_local"]
                force_overwrite = True
            elif "email" in label or "courriel" in label:
                target_val = CANDIDATE["email"]
                force_overwrite = True
            elif "linkedin" in label:
                target_val = CANDIDATE["linkedin"]
            elif "github" in label or "portfolio" in label:
                target_val = CANDIDATE["github"]
            elif "cover" in label or "lettre de motivation" in label:
                target_val = cover_letter_text or get_answer_for_question(label)
            elif any(k in label for k in ["salaire", "salary", "rémunération"]):
                target_val = "1500"
            elif any(k in label for k in ["an", "année", "year", "combien", "expérience", "experience"]):
                target_val = "2"
            elif any(k in label for k in ["which school", "favorite project", "projet", "why are you", "pourquoi", "motivations"]):
                target_val = get_answer_for_question(label)
            elif not curr_val:
                if placeholder == "DD/MM/YYYY":
                    target_val = CANDIDATE["arrival_date"]
                elif inp_type == "number":
                    target_val = "2"
                else:
                    target_val = CANDIDATE["school"]

            if target_val is not None:
                if (force_overwrite and curr_val != target_val) or (not curr_val):
                    await inp.scroll_into_view_if_needed()
                    await inp.click()
                    await inp.fill(target_val)
                    await asyncio.sleep(0.25)
    except Exception as e:
        print(f"    Erreur remplissage inputs SmartApply: {e}", flush=True)


async def fill_smartapply_questions(page: Page, cover_letter_text: str = ""):
    """Fills all fields on the current step of Indeed SmartApply using multi-pass DOM resolution."""
    # Accept cookie banner if present
    try:
        cookie_btn = page.locator("button#onetrust-accept-btn-handler").first
        if await cookie_btn.count() > 0 and await cookie_btn.is_visible():
            await cookie_btn.click()
            await asyncio.sleep(0.5)
    except Exception:
        pass

    # Pass 1: Radio groups (triggers conditional dates / follow-up fields)
    await _fill_fieldset_radios(page)

    # Pass 2: Custom combobox dropdowns
    await _fill_custom_dropdowns(page)

    # Pass 3: Text, date, number inputs & textareas (picks up conditional fields mounted in Pass 1/2)
    await _fill_text_inputs(page, cover_letter_text)

    # Pass 4: Checkboxes (Consent / RGPD / required checkboxes, skip email alert opt-in)
    try:
        cbs = await page.locator("input[type='checkbox']:visible").all()
        for cb in cbs:
            lbl = await _get_element_question_label(cb)
            if "alerte" in lbl or "alert" in lbl:
                continue
            if not await cb.is_checked():
                await cb.scroll_into_view_if_needed()
                await cb.click()
                await asyncio.sleep(0.2)
    except Exception:
        pass


async def _extract_validation_error_question(page: Page) -> Optional[str]:
    """Checks for Indeed SmartApply validation errors and extracts the offending question label."""
    try:
        return await page.evaluate("""() => {
            const err = Array.from(document.querySelectorAll('*')).find(
                el => el.innerText && el.innerText.includes('Répondez à cette question pour continuer') && el.children.length === 0
            );
            if (!err) return null;
            let cur = err.parentElement;
            for (let depth = 0; depth < 6 && cur && cur !== document.body; depth++) {
                const txt = (cur.innerText || '').trim();
                if (txt.includes('?') || txt.includes('*')) {
                    const lines = txt.split('\\n').map(l => l.trim()).filter(l => l && !l.includes('Répondez à cette question'));
                    if (lines.length > 0) return lines[0];
                }
                cur = cur.parentElement;
            }
            return 'Question requise non répondue';
        }""")
    except Exception:
        return None


def _is_confirmation_page(url: str, body_lower: str) -> bool:
    u = (url or "").lower()
    if "confirmation" in u or "post-apply" in u:
        return True
    return any(
        k in body_lower
        for k in [
            "votre candidature a bien été envoyée",
            "votre candidature a été envoyée",
            "votre candidature a été transmise",
            "candidature envoyée",
            "merci d'avoir postulé",
            "application submitted",
            "your application has been submitted",
        ]
    )


async def handle_indeed_job(
    page: Page, company: str, title: str, url: str, cover_letter_text: str = ""
) -> Tuple[str, str]:
    """
    Processes an Indeed job posting:
    - Checks if expired, closed, or already applied.
    - If native SmartApply, runs multi-step flow until confirmed submission.
    - If external ATS, follows redirect and returns external destination URL.
    """
    print(f"\n🎯 [Indeed] Abriendo oferta: {company} — {title}", flush=True)
    print(f"🔗 {url}", flush=True)

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=35000)
        await asyncio.sleep(2.5)
    except Exception as e:
        return "error", f"Failed to load job page: {e}"

    body_text = (await page.locator("body").inner_text()).lower()

    # Check if already applied directly on Indeed job view
    if any(k in body_text for k in ["candidature envoyée le", "vous avez déjà postulé", "vous avez postulé à cette offre"]):
        print(f"  ✅ [Indeed] Ya figuraba como postulada: {company} - {title}", flush=True)
        return "applied", f"Already applied on Indeed ({url})"

    # Check if job is expired or closed
    if any(
        k in body_text
        for k in [
            "cette offre a expiré",
            "cette offre n'est plus disponible",
            "job has expired",
            "candidatures fermées",
            "cette offre est clôturée",
        ]
    ):
        print(f"  ⚪ [Indeed] Oferta expirada o cerrada: {company} - {title}", flush=True)
        return "closed", "Job expired on Indeed"

    # Case 1: Native SmartApply ("Postuler maintenant")
    smart_apply_selector = "a:has-text('Postuler maintenant'), button:has-text('Postuler maintenant'), a[href*='smartapply.indeed.com']"
    if await page.locator(smart_apply_selector).count() > 0:
        clicked_apply = await click_visible_button(page, smart_apply_selector)
        if clicked_apply:
            print(f"  ⚡ [Indeed SmartApply] Iniciando candidatura para {company}...", flush=True)
            await asyncio.sleep(3.5)

            stuck_count = 0
            for step in range(1, 11):
                # Wait for SmartApply preview/step loader to finish rendering
                for _wait in range(16):
                    body_check = (await page.locator("body").inner_text()).lower()
                    if "préparation de l'aperçu" in body_check or "chargement" in body_check:
                        await asyncio.sleep(0.5)
                    else:
                        break

                curr_url = page.url
                body_lower = (await page.locator("body").inner_text()).lower()

                if _is_confirmation_page(curr_url, body_lower):
                    print(f"  🎉 ¡Candidatura Indeed enviada con éxito para {company}!", flush=True)
                    return "applied", f"Confirmed Indeed SmartApply submission on {curr_url}"

                print(f"    -> [SmartApply Paso {step}] Rellenando datos en {curr_url}...", flush=True)
                await fill_smartapply_questions(page, cover_letter_text)
                await asyncio.sleep(0.8)

                # Look for final submit button (excluding nav links)
                submit_selector = (
                    "button:has-text('Déposer ma candidature'), "
                    "button:has-text('Déposer votre candidature'), "
                    "button:has-text('Envoyer votre candidature'), "
                    "button:has-text('Envoyer ma candidature'), "
                    "button:has-text('Soumettre votre candidature'), "
                    "button:has-text('Submit your application'), "
                    "button:has-text('Postuler'):not(:has-text('maintenant')):not(:has-text('offre'))"
                )
                if "review" in curr_url.lower():
                    for _w in range(10):
                        if await page.locator(submit_selector).count() > 0:
                            break
                        await asyncio.sleep(0.5)

                clicked_submit = await click_visible_button(page, submit_selector)
                if clicked_submit:
                    print(f"    🚀 [SmartApply] Pulsado botón final '{clicked_submit}'...", flush=True)
                    await asyncio.sleep(6)
                    after_url = page.url
                    after_body = (await page.locator("body").inner_text()).lower()
                    if _is_confirmation_page(after_url, after_body):
                        print(f"  🎉 ¡Candidatura Indeed confirmada para {company}!", flush=True)
                        return "applied", f"Confirmed Indeed SmartApply submission on {after_url}"
                    # Check if a captcha or extra confirmation blocked final submit
                    await asyncio.sleep(2)
                    after_body2 = (await page.locator("body").inner_text()).lower()
                    if _is_confirmation_page(page.url, after_body2):
                        return "applied", f"Confirmed Indeed SmartApply submission on {page.url}"
                    return "needs_user_input", f"Submit clicked on {page.url} but awaiting captcha/confirmation"

                # Otherwise click review / continue button
                next_selector = (
                    "button:has-text('Vérifier votre candidature'), "
                    "button:has-text('Vérifier'), "
                    "button:has-text('Continuer'), "
                    "button:has-text('Suivant')"
                )
                clicked_next = await click_visible_button(page, next_selector)
                if not clicked_next:
                    break

                await asyncio.sleep(3)
                new_url = page.url
                if new_url == curr_url:
                    stuck_count += 1
                    q_err = await _extract_validation_error_question(page)
                    if stuck_count >= 2 and q_err:
                        print(f"  ⚠️ [SmartApply] Pregunta bloqueante detectada: {q_err}", flush=True)
                        return "needs_user_input", f"Unanswered question: {q_err}"
                else:
                    stuck_count = 0

            final_body = (await page.locator("body").inner_text()).lower()
            if _is_confirmation_page(page.url, final_body):
                return "applied", f"Confirmed Indeed SmartApply submission on {page.url}"

            q_err = await _extract_validation_error_question(page)
            if q_err:
                return "needs_user_input", f"Unanswered question: {q_err}"
            return "needs_user_input", "SmartApply requires manual input or Captcha"

    # Case 2: External redirect ("Continuer pour postuler")
    ext_apply_link = page.locator("a:has-text('Continuer pour postuler'), a[href*='applystart']").first
    if await ext_apply_link.count() > 0 and await ext_apply_link.is_visible():
        href = await ext_apply_link.get_attribute("href")
        if href:
            href = urllib.parse.urljoin(page.url, href)
        print(f"  🌐 [Indeed -> External ATS] Link detectado: {href}", flush=True)
        try:
            await page.goto(href, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(4)
            dest_url = page.url
            print(f"  ↪️ Redirigido a portal externo: {dest_url}", flush=True)
            return "external_ats", dest_url
        except Exception:
            return "external_ats", href or url

    return "closed", "No active apply button found on Indeed"
