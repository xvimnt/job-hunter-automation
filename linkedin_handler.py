import asyncio
import sqlite3
import urllib.parse
from pathlib import Path
from playwright.async_api import Page
from wttj_form_autofill import CV_PATH, DB_PATH, get_answer_for_question

async def fill_linkedin_modal_step(page: Page, cover_letter_text: str = ""):
    """Rellena todos los campos visibles en el paso actual del modal Easy Apply (SDUI o clásico)."""
    # 1. Seleccionar código de país Francia ('fr') si hay un select de teléfono
    try:
        await page.evaluate("""() => {
            const selects = Array.from(document.querySelectorAll('select'));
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
        tel_inp = page.locator("input[type='tel'], input[id*='phoneNumber']").first
        if await tel_inp.count() > 0 and await tel_inp.is_visible():
            await tel_inp.fill("0753425809")
    except Exception:
        pass

    # 3. Seleccionar el CV en francés o IA si hay lista de radios de CV
    try:
        await page.evaluate("""() => {
            const radios = Array.from(document.querySelectorAll("input[type='radio']"));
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

    # 4. Responder inputs de texto / número en pasos de preguntas usando Playwright fill() para activar React state
    try:
        text_inputs = page.locator("input[type='text']:visible, input[type='number']:visible")
        t_count = await text_inputs.count()
        for i in range(t_count):
            inp = text_inputs.nth(i)
            inp_id = await inp.get_attribute("id") or ""
            # Ignorar barra de búsqueda superior de LinkedIn
            if inp_id in ["_r_8_", "_r_6_"]:
                continue
            val = await inp.input_value()
            if val and len(val.strip()) > 0:
                continue
            aria = (await inp.get_attribute("aria-label") or "").lower()
            lbl = await inp.evaluate("el => (el.labels && el.labels[0] ? el.labels[0].innerText : '')")
            q_text = (aria + " " + lbl).lower()
            if not q_text.strip():
                continue

            if any(k in q_text for k in ["combien", "how many", "year", "année", "ans", "experience", "expérience", "mois", "month", "n8n", "python"]):
                await inp.fill("2")
            elif any(k in q_text for k in ["diplôme", "diplome", "degree", "niveau"]):
                await inp.fill("Bachelor / Bac+3 en Intelligence Artificielle (ECE Paris)")
            elif any(k in q_text for k in ["disponibilité", "disponibilite", "start", "date"]):
                await inp.fill("Immédiatement / dès que possible (stage 6 mois)")
            elif any(k in q_text for k in ["city", "ville", "location"]):
                await inp.fill("Paris")
            elif any(k in q_text for k in ["salary", "salaire", "rémunération"]):
                await inp.fill("1500")
            else:
                await inp.fill("2")
    except Exception:
        pass

    # 4b. Responder textareas visibles en pasos de preguntas (ej. Sia Partners)
    try:
        textareas = page.locator("textarea:visible")
        ta_count = await textareas.count()
        for i in range(ta_count):
            ta = textareas.nth(i)
            val = await ta.input_value()
            if val and len(val.strip()) > 0:
                continue
            aria = (await ta.get_attribute("aria-label") or "").lower()
            lbl = await ta.evaluate("el => (el.labels && el.labels[0] ? el.labels[0].innerText : '')")
            q_text = (aria + " " + lbl).lower()
            if any(k in q_text for k in ["disponibilité", "disponibilite", "date", "quand", "start"]):
                await ta.fill("Disponible immédiatement pour un stage de 6 mois à temps plein.")
            elif any(k in q_text for k in ["entendu parler", "hear about", "connu", "source"]):
                await ta.fill("LinkedIn et recherches sur vos projets en Intelligence Artificielle.")
            else:
                await ta.fill(get_answer_for_question(q_text))
    except Exception:
        pass

    # 4c. Marcar checkboxes requeridos dentro del modal (consentimiento, términos, opciones múltiples como Theodo/SOCOTEC)
    try:
        await page.evaluate("""() => {
            const cbs = Array.from(document.querySelectorAll("input[type='checkbox']"));
            for (const cb of cbs) {
                const aria = (cb.getAttribute('aria-label') || '').toLowerCase();
                // Ignorar el toggle de alerta de empleo y el de 'Follow company'
                if (aria.includes('set alert') || aria.includes('alerte') || aria.includes('follow')) continue;
                const parentTxt = (cb.parentElement ? cb.parentElement.innerText : '').toLowerCase();
                if (parentTxt.includes('follow ') || parentTxt.includes('suivre ')) continue;
                if (!cb.checked) {
                    cb.click();
                }
            }
        }""")
    except Exception:
        pass

    # 5. Selects vacíos (Yes/No, idiomas, nivel de estudios)
    try:
        await page.evaluate("""() => {
            const selects = Array.from(document.querySelectorAll('select'));
            for (const s of selects) {
                if (!s.value || s.value === '' || s.selectedIndex <= 0) {
                    const yesOpt = Array.from(s.options).find(o => {
                        const t = o.text.toLowerCase();
                        return t === 'yes' || t === 'oui' || t.includes('native') || t.includes('fluent') || t.includes('bilingue') || t.includes('courant');
                    });
                    if (yesOpt) {
                        s.value = yesOpt.value;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    } else if (s.options.length > 1) {
                        s.selectedIndex = 1;
                        s.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }
            }
        }""")
    except Exception:
        pass

    # 6. Radio buttons de preguntas Sí/No (SDUI agrupa por name o por aria-label idéntico)
    try:
        await page.evaluate("""() => {
            const radios = Array.from(document.querySelectorAll("input[type='radio']"));
            const groups = {};
            for (const r of radios) {
                const aria = r.getAttribute('aria-label') || '';
                if (aria.toLowerCase().includes('.pdf') || aria.toLowerCase().includes('.docx')) continue;
                const key = r.name || aria || r.id;
                if (!groups[key]) groups[key] = [];
                groups[key].push(r);
            }
            for (const key of Object.keys(groups)) {
                const grp = groups[key];
                if (!grp.some(r => r.checked)) {
                    // Seleccionar la primera opción ('Yes' / 'Oui')
                    grp[0].click();
                }
            }
        }""")
    except Exception:
        pass


async def handle_linkedin_job(page: Page, company: str, title: str, url: str, cover_letter_text: str = ""):
    print(f"\n🔗 [LinkedIn] Abriendo oferta: {company} - {title}", flush=True)
    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await asyncio.sleep(3.5)

    main_txt = await page.locator("main").inner_text() if await page.locator("main").count() > 0 else await page.locator("body").inner_text()
    lower_txt = main_txt.lower()

    if "application submitted" in lower_txt or "candidature envoyée" in lower_txt:
        print(f"  ✅ [LinkedIn] Ya postulado previamente en {company}.", flush=True)
        return "applied", "Already applied on LinkedIn (Application submitted)"

    if any(k in lower_txt for k in ["not currently accepting applications", "no longer accepting applications", "n’accepte plus de candidatures", "plus de candidatures"]):
        print(f"  ⚪ [LinkedIn] Oferta cerrada por el empleador: {company} - {title}", flush=True)
        return "closed", "Job closed on LinkedIn (Not currently accepting applications)"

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
            before_txt = await modal_loc.inner_text() if await modal_loc.count() > 0 else ""

            review_btn = page.locator(
                "button:has-text('Review'), "
                "button:has-text('Vérifier'), "
                "button[aria-label*='Review']"
            ).first
            if await review_btn.count() > 0 and await review_btn.is_visible():
                print(f"  -> [LinkedIn Easy Apply] Paso {step+1}: Pulsando 'Review'...", flush=True)
                await review_btn.click()
                await asyncio.sleep(2)
                after_txt = await modal_loc.inner_text() if await modal_loc.count() > 0 else ""
                stalled_steps = stalled_steps + 1 if after_txt == before_txt and before_txt else 0
                if stalled_steps >= 2:
                    break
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
                after_txt = await modal_loc.inner_text() if await modal_loc.count() > 0 else ""
                if after_txt == before_txt and before_txt:
                    stalled_steps += 1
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

        return "needs_user_input", "LinkedIn Easy Apply modal stalled on custom mandatory questions"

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

    return "unknown", "No apply button found on LinkedIn page"
