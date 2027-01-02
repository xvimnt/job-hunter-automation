import asyncio
import sqlite3
import urllib.parse
from pathlib import Path
from playwright.async_api import Page
from wttj_form_autofill import CANDIDATE, CV_PATH, DB_PATH, get_answer_for_question

async def fill_linkedin_modal_step(page: Page, cover_letter_text: str = ""):
    """Rellena todos los campos visibles en el paso actual del modal Easy Apply (SDUI o clásico)."""
    modal = page.locator("[role='dialog'], .jobs-easy-apply-modal").first
    scope = modal if await modal.count() > 0 else page

    # 1. Seleccionar código de país Francia ('fr') si hay un select de teléfono
    try:
        await scope.evaluate("""(root) => {
            const selects = Array.from((root || document).querySelectorAll('select'));
            for (const s of selects) {
                const lbl = ((s.labels && s.labels[0] ? s.labels[0].innerText : '') + ' ' + (s.getAttribute('aria-label') || '')).toLowerCase();
                if (lbl.includes('country') || lbl.includes('pays') || lbl.includes('code')) {
                    const frOpt = Array.from(s.options).find(o => o.value === 'fr' || o.text.toLowerCase().includes('france'));
                    if (frOpt && s.value !== frOpt.value) {
                        s.value = frOpt.value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }
            }
        }""")
    except Exception:
        pass

    # 2. Teléfono
    try:
        tel_inp = scope.locator("input[type='tel'], input[id*='phoneNumber']").first
        if await tel_inp.count() > 0 and await tel_inp.is_visible():
            await tel_inp.fill("0753425809")
    except Exception:
        pass

    # 3. Seleccionar el CV en francés o IA si hay lista de radios de CV
    try:
        await scope.evaluate("""(root) => {
            const radios = Array.from((root || document).querySelectorAll("input[type='radio']"));
            const cvRadio = radios.find(r => {
                const aria = (r.getAttribute('aria-label') || '').toLowerCase();
                return aria.includes('fr_style.pdf') || aria.includes('(ai).pdf') || aria.includes('javier_monterroso');
            });
            if (cvRadio && !cvRadio.checked) {
                cvRadio.click();
            }
        }""")
    except Exception:
        pass

    # 3b. Inputs de fecha nativos (type='date')
    try:
        date_inputs = scope.locator("input[type='date']:visible")
        for i in range(await date_inputs.count()):
            dinp = date_inputs.nth(i)
            if not (await dinp.input_value()).strip():
                await dinp.fill("2027-01-04")
    except Exception:
        pass

    # 4. Responder inputs de texto / número en pasos de preguntas usando Playwright fill() para activar React state
    try:
        text_inputs = scope.locator("input[type='text']:visible, input[type='number']:visible")
        t_count = await text_inputs.count()
        for i in range(t_count):
            inp = text_inputs.nth(i)
            inp_id = await inp.get_attribute("id") or ""
            ph = (await inp.get_attribute("placeholder") or "").lower()
            # Ignorar barra de búsqueda superior de LinkedIn si cayera en scope
            if inp_id in ["_r_4_", "_r_6_", "_r_8_"] or ph in ("search", "rechercher"):
                continue
            val = await inp.input_value()
            if val and len(val.strip()) > 0:
                continue
            aria = (await inp.get_attribute("aria-label") or "").lower()
            lbl = await inp.evaluate("""el => {
                if (el.labels && el.labels[0] && el.labels[0].innerText.trim()) return el.labels[0].innerText;
                const box = el.closest('.fb-dash-form-element, fieldset, [data-test-form-element]');
                if (box) {
                    const l = box.querySelector('label, legend, span[aria-hidden="true"]');
                    if (l && l.innerText.trim()) return l.innerText;
                    if (box.innerText.trim()) return box.innerText.slice(0, 180);
                }
                let p = el.parentElement;
                for (let k = 0; k < 6 && p; k++) {
                    const t = (p.innerText || '').trim();
                    if (t) return t.slice(0, 180);
                    p = p.parentElement;
                }
                return '';
            }""")
            q_text = (aria + " " + lbl + " " + ph).lower()
            if not q_text.strip() and await modal.count() == 0:
                continue

            if "dd/mm/yyyy" in ph or "jj/mm/aaaa" in ph:
                await inp.fill("01/04/2027")
            elif "yyyy-mm-dd" in ph:
                await inp.fill("2027-04-01")
            elif "mm/dd/yyyy" in ph or "mm/jj/aaaa" in ph:
                await inp.fill("04/01/2027")
            elif any(k in q_text for k in ["when would you be available", "available to start", "start date", "date de début", "disponibilité", "disponibilite", "quand êtes-vous disponible", "quand etes-vous disponible", "commencer à travailler", "prise de poste"]):
                if "dd/mm" in q_text or "jj/mm" in q_text:
                    await inp.fill("01/04/2027")
                elif "yyyy-mm-dd" in q_text:
                    await inp.fill("2027-04-01")
                else:
                    await inp.fill("04/01/2027")
            elif any(k in q_text for k in ["duration", "durée", "duree", "how long"]):
                await inp.fill("CDI / Full-time")
            elif any(k in q_text for k in ["school", "école", "ecole", "university"]):
                await inp.fill(CANDIDATE.get("school", "ECE OMNES"))
            elif "linkedin" in q_text:
                await inp.fill(CANDIDATE.get("linkedin", "https://www.linkedin.com/in/xvimnt"))
            elif "github" in q_text or "portfolio" in q_text or "website" in q_text:
                await inp.fill(CANDIDATE.get("github", "https://github.com/xvimnt"))
            elif any(k in q_text for k in ["llm", "genai", "gen ai", "agent", "rag", "langchain", "pytorch", "tensorflow"]):
                await inp.fill("2")
            elif any(k in q_text for k in ["combien", "how many", "year", "année", "ans", "experience", "expérience", "python", "react", "typescript", "javascript", "java", "node", "nest", "next", "sql", "docker", "aws", "cloud", "api", "fullstack", "full-stack", "full stack", "backend", "frontend", "software", "développement", "developpement", "git"]):
                await inp.fill("6")
            elif any(k in q_text for k in ["notice", "préavis", "preavis", "délai"]):
                await inp.fill("0" if (await inp.get_attribute("type") or "") == "number" else "Immediate")
            elif any(k in q_text for k in ["postal", "zip", "code postal"]):
                await inp.fill(CANDIDATE.get("postal_code", "92400"))
            elif any(k in q_text for k in ["diplôme", "diplome", "degree", "niveau"]):
                await inp.fill(CANDIDATE.get("highest_diploma", "Bac +3 (Licence / Bachelor)"))
            elif any(k in q_text for k in ["city", "ville", "location", "localisation"]):
                await inp.fill(CANDIDATE.get("city", "Paris"))
            elif any(k in q_text for k in ["salary", "salaire", "rémunération", "remuneration", "compensation", "prétentions", "pretentions", "tjm"]):
                await inp.fill("65000")
            elif not q_text.strip():
                await inp.fill("01/04/2027")
            elif (await inp.get_attribute("type") or "") == "number":
                await inp.fill("6")
            else:
                # Leave truly unknown text questions blank instead of stuffing "6"
                continue
    except Exception:
        pass

    # 4b. Responder textareas visibles en pasos de preguntas (ej. Sia Partners, Robeauté)
    try:
        textareas = scope.locator("textarea:visible")
        ta_count = await textareas.count()
        for i in range(ta_count):
            ta = textareas.nth(i)
            val = await ta.input_value()
            if val and len(val.strip()) > 0:
                continue
            aria = (await ta.get_attribute("aria-label") or "").lower()
            lbl = await ta.evaluate("""el => {
                if (el.labels && el.labels[0]) return el.labels[0].innerText;
                const box = el.closest('.fb-dash-form-element, fieldset, [data-test-form-element], div');
                return box ? box.innerText.slice(0, 160) : '';
            }""")
            q_text = (aria + " " + lbl).lower()
            if any(k in q_text for k in ["disponibilité", "disponibilite", "date", "quand", "start"]):
                await ta.fill("Part-time / contract immediately; full-time (CDI) from April 2027.")
            elif any(k in q_text for k in ["entendu parler", "hear about", "connu", "source"]):
                await ta.fill("LinkedIn")
            else:
                await ta.fill(get_answer_for_question(q_text))
    except Exception:
        pass

    # 4c. Marcar SOLO checkboxes de consentimiento/privacidad (NUNCA marcar idiomas/ubicaciones/opciones múltiples a ciegas)
    try:
        await scope.evaluate("""(root) => {
            const consentKw = [
                'consent', 'i consent', 'privacy', 'privacy notice', 'rgpd', 'gdpr',
                'terms', 'conditions', 'agree', 'i agree', 'acknowledge', 'declare',
                'politique de confidentialité', 'confidentialite', 'cgu',
                'j’accepte', "j'accepte", 'd’accord', "d'accord", 'certify'
            ];
            const cbs = Array.from((root || document).querySelectorAll("input[type='checkbox']"));
            for (const cb of cbs) {
                const aria = (cb.getAttribute('aria-label') || '').toLowerCase();
                if (aria.includes('set alert') || aria.includes('alerte') || aria.includes('follow')) continue;
                const box = cb.closest('fieldset, .fb-dash-form-element, [data-test-form-element], div');
                const boxTxt = (box ? box.innerText : '').toLowerCase();
                const lbl = (cb.labels && cb.labels[0] ? cb.labels[0].innerText : (cb.parentElement ? cb.parentElement.innerText : '')).toLowerCase();
                if (lbl.includes('follow ') || lbl.includes('suivre ')) continue;
                const combined = (lbl + ' ' + aria + ' ' + boxTxt).toLowerCase();
                const isConsent = consentKw.some(k => combined.includes(k));
                if (isConsent && !cb.checked) {
                    cb.scrollIntoView({ block: 'center' });
                    cb.click();
                }
            }
        }""")
    except Exception:
        pass

    # 5. Selects vacíos — SIEMPRE leer la pregunta; NUNCA elegir selectedIndex=1 ni 'Yes' a ciegas
    try:
        await scope.evaluate("""(root) => {
            const knownLangs = ['english', 'anglais', 'french', 'français', 'francais', 'spanish', 'espagnol'];
            const foreignLangs = ['arabic', 'arabe', 'dutch', 'nederlands', 'german', 'deutsch', 'italian', 'italien', 'chinese', 'mandarin', 'japanese', 'russian', 'portuguese'];
            const foreignCities = ['amsterdam', 'netherlands', 'holland', 'rotterdam', 'utrecht', 'london', 'berlin', 'munich', 'zurich', 'dublin', 'stockholm'];
            const negKw = ['rqth', 'disability', 'handicap', 'sponsorship', 'require a visa', 'need a visa'];
            const selects = Array.from((root || document).querySelectorAll('select'));
            for (const s of selects) {
                if (s.value && s.selectedIndex > 0) continue;
                const qBox = s.closest('.fb-dash-form-element, fieldset, [data-test-form-element], div');
                const qLbl = ((s.labels && s.labels[0] ? s.labels[0].innerText : '') + ' ' + (s.getAttribute('aria-label') || '') + ' ' + (qBox ? qBox.innerText.slice(0, 180) : '')).toLowerCase();
                const opts = Array.from(s.options).filter(o => o.value && !o.disabled);
                if (!opts.length) continue;

                let pick = null;
                if (qLbl.includes('gender') || qLbl.includes('genre') || qLbl.includes('sexe') || qLbl.includes('pronoun')) {
                    pick = opts.find(o => {
                        const t = o.text.trim().toLowerCase();
                        return t === 'male' || t === 'man' || t === 'homme' || t === 'masculin' || t.includes('he/him') || t.includes('he/his');
                    });
                } else if (foreignLangs.some(k => qLbl.includes(k)) || foreignCities.some(k => qLbl.includes(k)) || negKw.some(k => qLbl.includes(k))) {
                    pick = opts.find(o => ['no', 'non', 'none', 'aucun'].includes(o.text.trim().toLowerCase()));
                } else if (knownLangs.some(k => qLbl.includes(k))) {
                    pick = opts.find(o => ['fluent', 'c1', 'native', 'professional', 'courant', 'bilingue', 'yes', 'oui'].some(w => o.text.toLowerCase().includes(w)));
                } else if (qLbl.includes('country') || qLbl.includes('pays')) {
                    pick = opts.find(o => o.text.trim().toLowerCase() === 'france');
                } else if (qLbl.includes('school') || qLbl.includes('école') || qLbl.includes('ecole') || qLbl.includes('university')) {
                    pick = opts.find(o => o.text.toLowerCase().includes('ece')) || opts.find(o => ['other', 'autre', 'another'].some(w => o.text.toLowerCase().includes(w)));
                } else if (['cgu', 'confidentialité', 'confidentialite', 'privacy', 'gdpr', 'rgpd', "d'accord", 'd’accord', 'agree', 'consent', 'terms', 'conditions', 'politique'].some(k => qLbl.includes(k))) {
                    pick = opts.find(o => ['yes', 'oui'].includes(o.text.trim().toLowerCase()));
                } else if (['paris', 'île-de-france', 'ile-de-france', 'france', 'authorized', 'legally', 'autorisé', 'autorise', 'droit de travailler', 'eligible', 'éligible', 'hybride', 'hybrid', 'télétravail', 'teletravail', 'remote', 'présentiel', 'presentiel'].some(k => qLbl.includes(k))) {
                    pick = opts.find(o => ['yes', 'oui'].includes(o.text.trim().toLowerCase()));
                }
                if (pick) {
                    s.value = pick.value;
                    s.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }
        }""")
    except Exception:
        pass

    # 6. Radio buttons — SIEMPRE leer la pregunta; NUNCA pulsar grp[0] a ciegas
    try:
        await scope.evaluate("""(root) => {
            const knownLangs = ['english', 'anglais', 'french', 'français', 'francais', 'spanish', 'espagnol'];
            const foreignLangs = ['arabic', 'arabe', 'dutch', 'nederlands', 'german', 'deutsch', 'italian', 'italien', 'chinese', 'mandarin', 'japanese', 'russian', 'portuguese'];
            const foreignCities = ['amsterdam', 'netherlands', 'holland', 'rotterdam', 'utrecht', 'london', 'berlin', 'munich', 'zurich', 'dublin', 'stockholm'];
            const negKw = ['rqth', 'disability', 'handicap', 'sponsorship', 'require sponsorship', 'need sponsorship', 'employment visa', 'require a visa', 'need a visa', 'parrainage'];
            const getQText = (el) => {
                const box = el.closest('fieldset, .fb-dash-form-element, [data-test-form-element]');
                if (box && (box.innerText || '').trim().length > 12) return box.innerText.toLowerCase();
                let p = el.parentElement;
                for (let k = 0; k < 8 && p; k++) {
                    const t = (p.innerText || '').trim();
                    if (t.length >= 15 && t.length <= 500 && (t.includes('?') || t.includes('*'))) return t.toLowerCase();
                    p = p.parentElement;
                }
                return '';
            };
            const radios = Array.from((root || document).querySelectorAll("input[type='radio']"));
            const groups = {};
            for (const r of radios) {
                const aria = r.getAttribute('aria-label') || '';
                if (aria.toLowerCase().includes('.pdf') || aria.toLowerCase().includes('.docx')) continue;
                const key = r.name || aria || r.id;
                if (!groups[key]) groups[key] = [];
                groups[key].push(r);
            }
            const rLabel = (r) => ((r.labels && r.labels[0] ? r.labels[0].innerText : '') || r.getAttribute('aria-label') || (r.parentElement ? r.parentElement.innerText : '')).trim().toLowerCase();
            for (const key of Object.keys(groups)) {
                const grp = groups[key];
                if (grp.some(r => r.checked)) continue;
                const qLbl = getQText(grp[0]);
                let pick = null;
                if (qLbl.includes('gender') || qLbl.includes('genre') || qLbl.includes('sexe') || qLbl.includes('pronoun')) {
                    pick = grp.find(r => {
                        const t = rLabel(r);
                        return t === 'male' || t === 'man' || t === 'homme' || t === 'masculin' || t.includes('he/him') || t.includes('he/his');
                    });
                } else if (foreignLangs.some(k => qLbl.includes(k)) || foreignCities.some(k => qLbl.includes(k)) || negKw.some(k => qLbl.includes(k))) {
                    pick = grp.find(r => ['no', 'non'].includes(rLabel(r)));
                } else if (['cgu', 'confidentialité', 'confidentialite', 'privacy', 'gdpr', 'rgpd', "d'accord", 'd’accord', 'agree', 'consent', 'terms', 'conditions', 'politique'].some(k => qLbl.includes(k))) {
                    pick = grp.find(r => ['yes', 'oui'].includes(rLabel(r)));
                } else if (['stack', 'prédilection', 'predilection', 'techno', 'framework', 'langage', 'preferred language'].some(k => qLbl.includes(k))) {
                    const prefs = ['python', 'fastapi', 'react', 'next', 'typescript', 'node', 'nestjs', 'javascript'];
                    for (const p of prefs) {
                        const hit = grp.find(r => rLabel(r).includes(p));
                        if (hit) { pick = hit; break; }
                    }
                } else if (knownLangs.some(k => qLbl.includes(k)) || ['paris', 'île-de-france', 'ile-de-france', 'france', 'authorized', 'legally', 'autorisé', 'autorise', 'droit de travailler', 'eligible', 'éligible', 'hybride', 'hybrid', 'télétravail', 'teletravail', 'remote', 'présentiel', 'presentiel', 'commut', 'se déplacer', 'déplacements', 'onsite', 'on-site'].some(k => qLbl.includes(k))) {
                    pick = grp.find(r => ['yes', 'oui'].includes(rLabel(r)));
                }
                if (pick) pick.click();
            }
        }""")
    except Exception:
        pass


async def handle_linkedin_job(page: Page, company: str, title: str, url: str, cover_letter_text: str = ""):
    # Normalize regional subdomains (e.g. fr.linkedin.com) to www.linkedin.com so .www.linkedin.com li_at cookie is sent
    parsed_in = urllib.parse.urlparse(url)
    if parsed_in.netloc.lower().endswith(".linkedin.com") and parsed_in.netloc.lower() != "www.linkedin.com":
        url = urllib.parse.urlunparse(parsed_in._replace(netloc="www.linkedin.com"))
    print(f"\n🔗 [LinkedIn] Abriendo oferta: {company} - {title}", flush=True)
    for attempt in range(2):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            break
        except Exception as e:
            if attempt == 0 and ("interrupted by another navigation" in str(e).lower() or "err_aborted" in str(e).lower()):
                await asyncio.sleep(2)
                continue
            raise
    await asyncio.sleep(3.5)

    cur_url_low = (page.url or "").lower()
    if any(p in cur_url_low for p in ("/login", "/authwall", "/checkpoint/", "/uas/login")):
        print(f"  🔒 [LinkedIn] Redirigido a login/authwall ({page.url}). Re-login requerido.", flush=True)
        return "auth_required", f"LinkedIn redirected to login/authwall: {page.url}"

    # Detect unauthenticated public/guest job view (where Apply opens a sign-in modal instead of Easy Apply / /safety/go/)
    guest_markers = await page.locator(
        "button[data-tracking-control-name*='contextual-sign-in-modal']:visible, "
        "a[href*='/signup/cold-join']:visible, "
        ".contextual-sign-in-modal__join-link:visible"
    ).count()
    has_auth_apply = await page.locator(
        "button.jobs-apply-button:visible, "
        "a.jobs-apply-button:visible, "
        "button[aria-label^='Easy Apply']:visible, "
        "button[aria-label^='Candidature simplifiée']:visible, "
        "a[href*='/safety/go/']"
    ).count()
    if guest_markers > 0 and has_auth_apply == 0:
        print(f"  🔒 [LinkedIn] Sesión expirada / vista pública (guest) detectada para {company} ({guest_markers} marcadores sign-in). Re-login requerido.", flush=True)
        return "auth_required", "LinkedIn session expired or invalidated (public guest view served; contextual sign-in modal detected)"

    main_txt = await page.locator("main").inner_text() if await page.locator("main").count() > 0 else await page.locator("body").inner_text()
    lower_txt = main_txt.lower()

    if "application submitted" in lower_txt or "candidature envoyée" in lower_txt:
        print(f"  ✅ [LinkedIn] Ya postulado previamente en {company}.", flush=True)
        return "applied", "Already applied on LinkedIn (Application submitted)"

    if any(k in lower_txt for k in [
        "not currently accepting applications",
        "no longer accepting applications",
        "n’accepte plus de candidatures",
        "plus de candidatures",
        "unable to load the page",
        "job id provided may not be valid",
        "job posting has been removed",
        "the job posting has been removed",
        "this job is no longer available",
        "cette offre a été supprimée",
        "offre d’emploi introuvable",
        "offre d'emploi introuvable",
    ]):
        print(f"  ⚪ [LinkedIn] Oferta cerrada/eliminada por el empleador: {company} - {title}", flush=True)
        return "closed", "Job closed or removed on LinkedIn"

    # Narrow Easy Apply detection so it never clicks promoted job cards inside <main>
    easy_btn = None
    candidates = page.locator(
        "button.jobs-apply-button:visible, "
        "button[aria-label^='Easy Apply']:visible, "
        "button[aria-label^='Candidature simplifiée']:visible"
    )
    cnt = await candidates.count()
    for i in range(cnt):
        cand = candidates.nth(i)
        txt_clean = (await cand.inner_text() or "").strip().lower()
        aria = (await cand.get_attribute("aria-label") or "").strip().lower()
        if txt_clean in ("easy apply", "candidature simplifiée") or aria.startswith("easy apply") or aria.startswith("candidature simplifiée"):
            easy_btn = cand
            break

    if easy_btn is None:
        # Fallback: strict top-level buttons whose stripped text is exact match
        main_btns = page.locator("main button:visible")
        m_cnt = await main_btns.count()
        for i in range(min(m_cnt, 25)):
            cand = main_btns.nth(i)
            txt_clean = (await cand.inner_text() or "").strip().lower()
            if txt_clean in ("easy apply", "candidature simplifiée"):
                easy_btn = cand
                break

    if easy_btn is not None:
        print(f"  ⚡ [LinkedIn Easy Apply] Botón detectado para {company}. Abriendo formulario...", flush=True)
        await easy_btn.click()
        await asyncio.sleep(3)

        stalled_steps = 0
        for step in range(10):
            await fill_linkedin_modal_step(page, cover_letter_text)
            await asyncio.sleep(1)

            submit_btn = page.locator(
                "button:has-text('Submit application'), "
                "button:has-text('Envoyer la candidature'), "
                "button[aria-label*='Submit application'], "
                "button[aria-label*='Envoyer la candidature']"
            ).first
            if await submit_btn.count() > 0 and await submit_btn.is_visible():
                print(f"  🚀 [LinkedIn Easy Apply] Pulsando 'Submit application' (Paso {step+1})...", flush=True)
                await submit_btn.click()
                await asyncio.sleep(4)
                post_submit_txt = (await page.locator("body").inner_text()).lower()
                if any(k in post_submit_txt for k in ["application submitted", "candidature envoyée", "your application was sent"]):
                    return "applied", "Confirmed LinkedIn Easy Apply submission"
                break

            modal_loc = page.locator("[role='dialog'], .jobs-easy-apply-modal").first
            before_step = await page.evaluate("""() => {
                const m = document.querySelector("[role='dialog'], .jobs-easy-apply-modal");
                if (!m) return '';
                const pg = m.querySelector("progress, [role='progressbar']");
                const pgVal = pg ? (pg.getAttribute('value') || pg.getAttribute('aria-valuenow') || '') : '';
                const match = (m.innerText || '').match(/\\b(\\d+\\/\\d+)\\s*pages?\\b/i);
                return pgVal + '|' + (match ? match[1] : (m.innerText || '').slice(0, 120));
            }""")
            before_txt = before_step or (await modal_loc.inner_text() if await modal_loc.count() > 0 else "")

            review_btn = page.locator(
                "button:has-text('Review'), "
                "button:has-text('Vérifier'), "
                "button[aria-label*='Review']"
            ).first
            if await review_btn.count() > 0 and await review_btn.is_visible():
                print(f"  -> [LinkedIn Easy Apply] Paso {step+1}: Pulsando 'Review'...", flush=True)
                await review_btn.click()
                await asyncio.sleep(2)
                after_step = await page.evaluate("""() => {
                    const m = document.querySelector("[role='dialog'], .jobs-easy-apply-modal");
                    if (!m) return '';
                    const pg = m.querySelector("progress, [role='progressbar']");
                    const pgVal = pg ? (pg.getAttribute('value') || pg.getAttribute('aria-valuenow') || '') : '';
                    const match = (m.innerText || '').match(/\\b(\\d+\\/\\d+)\\s*pages?\\b/i);
                    return pgVal + '|' + (match ? match[1] : (m.innerText || '').slice(0, 120));
                }""")
                after_txt = after_step or (await modal_loc.inner_text() if await modal_loc.count() > 0 else "")
                if after_txt == before_txt and before_txt:
                    stalled_steps += 1
                    low_after = after_txt.lower()
                    if any(k in low_after for k in ("dd/mm/yyyy", "yyyy-mm-dd", "mm/dd/yyyy", "enter a valid")):
                        new_val = (
                            "04/01/2027" if "dd/mm/yyyy" in low_after
                            else "2027-01-04" if "yyyy-mm-dd" in low_after
                            else "01/04/2027" if "mm/dd/yyyy" in low_after
                            else "January 2027"
                        )
                        try:
                            inps_d = modal_loc.locator("input[type='text']:visible")
                            for di in range(await inps_d.count()):
                                d_el = inps_d.nth(di)
                                if (await d_el.input_value()).strip() == "01/04/2027":
                                    await d_el.fill("")
                                    await d_el.fill(new_val)
                        except Exception:
                            pass
                    if stalled_steps >= 2:
                        break
                else:
                    stalled_steps = 0
                continue

            next_btn = page.locator(
                "button:has-text('Next'), "
                "button:has-text('Suivant'), "
                "button[aria-label*='Continue to next step'], "
                "button[aria-label*='Passez à l’étape suivante']"
            ).first
            if await next_btn.count() > 0 and await next_btn.is_visible():
                print(f"  -> [LinkedIn Easy Apply] Paso {step+1}: Pulsando 'Next'...", flush=True)
                await next_btn.click()
                await asyncio.sleep(2)
                after_step = await page.evaluate("""() => {
                    const m = document.querySelector("[role='dialog'], .jobs-easy-apply-modal");
                    if (!m) return '';
                    const pg = m.querySelector("progress, [role='progressbar']");
                    const pgVal = pg ? (pg.getAttribute('value') || pg.getAttribute('aria-valuenow') || '') : '';
                    const match = (m.innerText || '').match(/\\b(\\d+\\/\\d+)\\s*pages?\\b/i);
                    return pgVal + '|' + (match ? match[1] : (m.innerText || '').slice(0, 120));
                }""")
                after_txt = after_step or (await modal_loc.inner_text() if await modal_loc.count() > 0 else "")
                if after_txt == before_txt and before_txt:
                    stalled_steps += 1
                    low_after = after_txt.lower()
                    if any(k in low_after for k in ("dd/mm/yyyy", "yyyy-mm-dd", "mm/dd/yyyy", "enter a valid")):
                        new_val = (
                            "04/01/2027" if "dd/mm/yyyy" in low_after
                            else "2027-01-04" if "yyyy-mm-dd" in low_after
                            else "01/04/2027" if "mm/dd/yyyy" in low_after
                            else "January 2027"
                        )
                        try:
                            inps_d = modal_loc.locator("input[type='text']:visible")
                            for di in range(await inps_d.count()):
                                d_el = inps_d.nth(di)
                                if (await d_el.input_value()).strip() == "01/04/2027":
                                    await d_el.fill("")
                                    await d_el.fill(new_val)
                        except Exception:
                            pass
                    print(f"  ⚠️ [LinkedIn Easy Apply] Sin avance tras Next ({stalled_steps}/2)", flush=True)
                    if stalled_steps >= 2:
                        break
                else:
                    stalled_steps = 0
                continue

            break

        post_txt = (await page.locator("body").inner_text()).lower()
        if any(k in post_txt for k in ["application submitted", "candidature envoyée", "your application was sent"]):
            return "applied", "Confirmed LinkedIn Easy Apply submission"

        # Inspect exact missing/invalid required fields BEFORE dismissing so we can code handlers for them
        missing_detail = "LinkedIn Easy Apply modal stalled on custom mandatory questions"
        try:
            missing_list = await page.evaluate("""() => {
                const modal = document.querySelector("[role='dialog'], .jobs-easy-apply-modal") || document;
                const out = [];
                const errs = Array.from(modal.querySelectorAll(".artdeco-inline-feedback--error, [id*='error'], [class*='error']"))
                    .filter(el => el.offsetParent !== null && (el.innerText || '').trim());
                for (const e of errs) {
                    const box = e.closest('.fb-dash-form-element, fieldset, [data-test-form-element]') || e.parentElement;
                    const txt = (box ? box.innerText : e.innerText).replace(/\\s+/g, ' ').trim().slice(0, 140);
                    if (txt && !out.includes(txt)) out.push(txt);
                }
                return out.slice(0, 4);
            }""")
            if missing_list:
                missing_detail = "Missing field(s): " + " | ".join(missing_list)
                print(f"  🧩 [MISSING FIELDS] {missing_detail}", flush=True)
        except Exception:
            pass

        # Dismiss stalled modal cleanly before continuing
        try:
            dismiss_btn = page.locator("button[aria-label='Dismiss'], button[aria-label='Fermer'], button:has-text('Dismiss'), button:has-text('Fermer')").first
            if await dismiss_btn.count() > 0 and await dismiss_btn.is_visible():
                await dismiss_btn.click()
                await asyncio.sleep(1)
                discard_btn = page.locator("button:has-text('Discard'), button:has-text('Ignorer')").first
                if await discard_btn.count() > 0 and await discard_btn.is_visible():
                    await discard_btn.click()
                    await asyncio.sleep(1)
        except Exception:
            pass

        return "needs_user_input", missing_detail

    ext_link = page.locator(
        "a[aria-label*='Apply on company website'], "
        "a[aria-label*='Postuler sur le site'], "
        "a[href*='/safety/go/']"
    ).first

    if await ext_link.count() > 0:
        href = await ext_link.get_attribute("href")
        if href and "url=" in href:
            parsed = urllib.parse.urlparse(href)
            qs = urllib.parse.parse_qs(parsed.query)
            if "url" in qs:
                real_url = urllib.parse.unquote(qs["url"][0])
                print(f"  🌐 [LinkedIn -> External ATS] Redirección detectada hacia: {real_url}", flush=True)
                return "external_ats", real_url

    # External Apply button fallback (button.jobs-apply-button with Apply/Postuler text and no /safety/go/ link)
    ext_btn = None
    ext_cands = page.locator("button.jobs-apply-button:visible, a.jobs-apply-button:visible")
    e_cnt = await ext_cands.count()
    for i in range(e_cnt):
        cand = ext_cands.nth(i)
        txt_clean = (await cand.inner_text() or "").strip().lower()
        if txt_clean in ("apply", "postuler"):
            ext_btn = cand
            break

    if ext_btn is not None:
        print(f"  🌐 [LinkedIn External Apply] Pulsando botón '{(await ext_btn.inner_text()).strip()}' para capturar URL ATS...", flush=True)
        pages_before = len(page.context.pages)
        await ext_btn.click()
        await asyncio.sleep(3)
        if len(page.context.pages) > pages_before:
            new_tab = page.context.pages[-1]
            await asyncio.sleep(2)
            ext_url = new_tab.url
            await new_tab.close()
            if ext_url:
                print(f"  🌐 [LinkedIn -> External ATS (Tab)] URL capturada: {ext_url}", flush=True)
                return "external_ats", ext_url
        elif "linkedin.com" not in page.url.lower():
            ext_url = page.url
            print(f"  🌐 [LinkedIn -> External ATS] Redirección directa: {ext_url}", flush=True)
            return "external_ats", ext_url

    print(f"  ⚠️ [LinkedIn] Sin botón de postulación ni redirección ATS detectada para {company} - {title} (url={page.url})", flush=True)
    return "unknown", "No apply button found on LinkedIn page"
