import asyncio
import json
import os
import re
import sqlite3
from pathlib import Path
from playwright.async_api import async_playwright

BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
USER_DATA_DIR = "/Users/xvimnt/.local/share/job-hunter-agent/browser_user_data"
CV_PATH = Path(os.environ.get("JOB_HUNTER_CV_PATH", "/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_2027.pdf"))
DB_PATH = os.environ.get("JOB_HUNTER_DB_PATH", "/Users/xvimnt/.local/share/job-hunter-agent/applications.db")
PROFILE_PATH = Path(os.environ.get("JOB_HUNTER_PROFILE_PATH", "/Users/xvimnt/.local/share/job-hunter-agent/candidate_profile.json"))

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
    "headline": "Senior Full-Stack & AI Engineer · LLM Systems · UI/UX"
}

def get_browser():
    return BRAVE_PATH if os.path.exists(BRAVE_PATH) else CHROME_PATH

CANDIDATE_QA = {
    "project": (
        "At Ufinet, I architected a JSON-configurable hybrid LLM inference pipeline (combining rule-based logic with AI reasoning) "
        "running thousands of times daily on live telecom telemetry, cutting response time by 40%. Alongside it, I built a conversational "
        "AI assistant connected to internal APIs for device queries, IP resolution, and network-health analysis (+20% platform efficiency). "
        "I also integrated OpenAI API + web search at Pavus AI for structured JSON form auto-fill and PDF extraction with a LangChain agent."
    ),
    "why_internship": (
        "I am excited to join as a Full-Stack & AI Engineer because your team is building concrete, production AI products. "
        "With 6+ years of production full-stack experience (Python/FastAPI/Django, Node.js/NestJS, TypeScript/React/Next.js, Tailwind CSS, UI/UX) "
        "and 1+ year shipping LLM systems (conversational agents, structured JSON pipelines, LangChain) across international teams, "
        "I can contribute end-to-end from backend architecture and LLM reliability to polished product UI."
    ),
    "share_work": (
        "You can explore my GitHub (https://github.com/xvimnt) and portfolio (https://xvimnt.ai.studio) where I share production-oriented "
        "AI workflows and full-stack projects. My engineering focus is shipping reliable, maintainable services using FastAPI, NestJS, "
        "Next.js, LangChain, and strict structured JSON validation rather than isolated prototypes."
    ),
    "experience": (
        "I bring 6+ years of production software engineering experience across the USA, Spain, and Latin America, including 1+ year "
        "shipping LLM-powered systems (OpenAI API, LangChain, conversational agents, structured JSON inference pipelines). "
        "Core stack: Python, FastAPI, Django, Node.js, NestJS, TypeScript, React, Next.js, Tailwind CSS, Figma, PostgreSQL, DynamoDB, RabbitMQ, CI/CD."
    ),
    "default_question": (
        "Senior Full-Stack & AI Engineer with 6+ years of production experience (Python/FastAPI/NestJS, TypeScript/React/Next.js, UI/UX) "
        "and 1+ year shipping LLM systems (conversational agents, LangChain, structured JSON pipelines). Fluent in EN/FR/ES, based in Paris."
    )
}

def get_answer_for_question(label_or_text):
    text = (label_or_text or "").lower()
    if os.environ.get("JOB_HUNTER_MODE") == "student":
        if any(k in text for k in ["phone", "téléphone", "telephone", "numéro", "mobile"]):
            return CANDIDATE["phone"]
        if any(k in text for k in ["location", "ville", "city", "adresse", "localisation", "where are you based"]):
            return f"{CANDIDATE['city']}, {CANDIDATE['country']}"
        if any(k in text for k in ["disponibilité", "disponibilite", "availability", "horaire", "créneau", "start date", "date de début", "quand"]):
            return "Disponible immédiatement tous les samedis, dimanches et lundis toute la journée (18h à 24h/semaine)."
        if any(k in text for k in ["titre de séjour", "autorisation", "work permit", "visa", "légal"]):
            return "Oui, titulaire d'un titre de séjour étudiant autorisant le travail jusqu'à 964 heures par an."
        if any(k in text for k in ["salary", "prétentions", "rémunération", "compensation", "salaire"]):
            return "SMIC horaire / grille conventionnelle contrat étudiant"
        if any(k in text for k in ["why", "pourquoi", "motiva", "intérêt", "intéresse"]):
            return (
                "Étudiant trilingue (français C1, anglais courant, espagnol natif) à Paris, je suis disponible "
                "immédiatement chaque samedi, dimanche et lundi toute la journée. Dynamique, souriant et ponctuel, "
                "je souhaite m'investir durablement auprès d'une clientèle locale et internationale."
            )
        return (
            "Étudiant trilingue (FR/EN/ES) disponible immédiatement tous les samedis, dimanches et lundis "
            "pour un contrat étudiant (18h-24h/semaine), avec un excellent sens de l'accueil et du travail en équipe."
        )
    if any(k in text for k in ["phone", "téléphone", "telephone", "numéro", "mobile"]):
        return CANDIDATE["phone"]
    elif any(k in text for k in ["location", "ville", "city", "adresse", "localisation", "where are you based"]):
        return f"{CANDIDATE['city']}, {CANDIDATE['country']}"
    elif any(k in text for k in ["salary", "prétentions", "rémunération", "compensation", "gratification"]):
        return "According to role scope and level (open to discuss / market range for Senior Full-Stack & AI Engineer CDI)"
    elif any(k in text for k in ["disponibilité", "availability", "start date", "date de début", "quand"]):
        return "Part-time / contract immediately; full-time (CDI) from April 2027"
    elif any(k in text for k in ["nationalit"]):
        return CANDIDATE["nationality"]
    elif any(k in text for k in ["école", "ecole", "school", "établissement"]):
        return CANDIDATE["school"]
    elif any(k in text for k in ["linkedin"]):
        return CANDIDATE["linkedin"]
    elif any(k in text for k in ["github", "portfolio", "website"]):
        return CANDIDATE["github"]
    elif any(k in text for k in ["which school or personal project", "project did you enjoy", "projet préféré", "favorite project"]):
        return CANDIDATE_QA["project"]
    elif any(k in text for k in ["why are you interested", "pourquoi ce stage", "pourquoi souhaitez-vous", "interest in this internship", "incité à postuler", "motivations"]):
        return CANDIDATE_QA["why_internship"]
    elif any(k in text for k in ["github repository", "share a project", "partager un projet", "article, or experiment", "understand how you think"]):
        return CANDIDATE_QA["share_work"]
    elif any(k in text for k in ["expérience", "experience", "background", "parcours"]):
        return CANDIDATE_QA["experience"]
    else:
        return CANDIDATE_QA["default_question"]

async def fill_wttj_form(page, cover_letter_text=""):
    print("🤖 [PRE-INSPECT & AUTOFILL] Analyse complète du DOM de la fenêtre WTTJ...", flush=True)
    await asyncio.sleep(2)

    # 0. Si le tiroir/formulaire n'est pas encore ouvert, cliquer automatiquement sur Apply / Postuler
    if (
        await page.locator("[data-testid='apply-drawer'], [data-testid='apply-form-consent'], [data-testid='apply-form-submit']").count() == 0
    ):
        try:
            apply_btn = page.locator(
                "button[data-testid='job_header-button-apply']:visible, "
                "a[data-testid='job_header-button-apply']:visible, "
                "button:has-text('Apply'):visible, "
                "button:has-text('Postuler'):visible, "
                "a:has-text('Apply'):visible, "
                "a:has-text('Postuler'):visible"
            ).first
            if await apply_btn.count() > 0:
                href = (await apply_btn.get_attribute("href") or "").strip()
                if not (href.startswith("http") and "welcometothejungle.com" not in href.lower()):
                    print("  -> Clic automatique sur le bouton Apply/Postuler pour ouvrir le formulaire...", flush=True)
                    await apply_btn.scroll_into_view_if_needed()
                    await apply_btn.click()
                    try:
                        await page.locator("[data-testid='apply-drawer'], [data-testid='apply-form-consent'], [data-testid='apply-form-submit']").first.wait_for(state="attached", timeout=10000)
                    except Exception:
                        await asyncio.sleep(2.5)
        except Exception as e:
            print(f"  ⚠️ Erreur clic initial Apply: {e}", flush=True)

    scope = page.locator("[data-testid='apply-drawer']").first
    if await scope.count() == 0:
        scope = page

    # 1. Prénom
    try:
        fn = scope.locator("input[name='firstname'], input[placeholder*='Anita']").first
        if await fn.count() > 0 and await fn.is_visible():
            val = await fn.input_value()
            if not val:
                await fn.fill(CANDIDATE["first_name"])
                print(f"  -> Prénom: {CANDIDATE['first_name']}", flush=True)
    except Exception:
        pass

    # 2. Nom
    try:
        ln = scope.locator("input[name='lastname']").first
        if await ln.count() > 0 and await ln.is_visible():
            val = await ln.input_value()
            if not val:
                await ln.fill(CANDIDATE["last_name"])
                print(f"  -> Nom: {CANDIDATE['last_name']}", flush=True)
    except Exception:
        pass

    # 3. Email
    try:
        em = scope.locator("input[name='email']").first
        if await em.count() > 0 and await em.is_visible():
            val = await em.input_value()
            if not val:
                await em.fill(CANDIDATE["email"])
                print(f"  -> Email: {CANDIDATE['email']}", flush=True)
    except Exception:
        pass

    # 4. Téléphone
    try:
        ph = scope.locator("input[name='phone']").first
        if await ph.count() > 0 and await ph.is_visible():
            val = await ph.input_value()
            if not val:
                await ph.fill(CANDIDATE["phone_local"])
                print(f"  -> Téléphone: {CANDIDATE['phone_local']}", flush=True)
    except Exception:
        pass

    # 5. Poste actuel / Headline
    try:
        st = scope.locator("input[name='subtitle']").first
        if await st.count() > 0 and await st.is_visible():
            val = await st.input_value()
            if not val:
                await st.fill(CANDIDATE["headline"])
                print("  -> Titre professionnel inséré", flush=True)
    except Exception:
        pass

    # 6. Localisation / Ville
    try:
        loc = scope.locator("input[placeholder*='Londres, Paris']").first
        if await loc.count() > 0 and await loc.is_visible():
            val = await loc.input_value()
            if not val:
                city_country = f"{CANDIDATE['city']}, {CANDIDATE['country']}"
                await loc.fill(city_country)
                for _ in range(6):
                    await asyncio.sleep(0.5)
                    if await page.locator("[role='option']").count() > 0:
                        break
                opt = page.locator("[role='option']").first
                if await opt.count() > 0:
                    await opt.click()
                print(f"  -> Ville: {city_country}", flush=True)
    except Exception:
        pass

    # 7. LinkedIn & GitHub
    try:
        li = page.locator("input[name='media.media_linkedin']").first
        if await li.count() > 0 and await li.is_visible():
            if not await li.input_value():
                await li.fill("https://www.linkedin.com/in/xvimnt")
        gh = page.locator("input[name='media.media_github']").first
        if await gh.count() > 0 and await gh.is_visible():
            if not await gh.input_value():
                await gh.fill("https://github.com/xvimnt")
    except Exception:
        pass

    # 8. CV Upload (prefer uploading CV_PATH over profile CV when available)
    try:
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if CV_PATH.exists() and await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print(f"  -> CV attaché: {CV_PATH.name}", flush=True)
            await asyncio.sleep(2)
        else:
            profile_cv = page.locator("input[type='radio'][name='resume'][value='profile']").first
            if await profile_cv.count() > 0:
                await page.evaluate("""() => {
                    const r = document.querySelector("input[type='radio'][name='resume'][value='profile']");
                    if (r && !r.checked) r.click();
                }""")
                print("  -> CV du profil sélectionné", flush=True)
    except Exception as e:
        print(f"  Erreur attachement CV: {e}", flush=True)

    # 9. Questions personnalisées de type Textarea / Input
    try:
        q_locators = page.locator("textarea[name^='questions.'], input[name^='questions.']:not([type='radio']):not([type='checkbox']):not([type='file'])")
        q_count = await q_locators.count()
        if q_count > 0:
            print(f"  -> Détection de {q_count} questions texte employeur...", flush=True)
            for i in range(q_count):
                q_elem = q_locators.nth(i)
                if not await q_elem.is_visible():
                    continue
                current_val = await q_elem.input_value()
                if current_val and len(current_val.strip()) > 3:
                    continue
                q_id = await q_elem.get_attribute("id")
                label_text = ""
                if q_id:
                    lbl = page.locator(f"label[for='{q_id}']").first
                    if await lbl.count() > 0:
                        label_text = await lbl.inner_text()
                if not label_text:
                    label_text = await q_elem.evaluate("el => el.closest('div').innerText")
                answer = get_answer_for_question(label_text)
                await q_elem.fill(answer)
                print(f"  -> Question texte répondue: '{label_text[:45]}...'", flush=True)
                await asyncio.sleep(0.4)
    except Exception as e:
        print(f"  Erreur remplissage questions texte: {e}", flush=True)

    # 10. Listes déroulantes personnalisées Downshift (div[name^='questions.'])
    try:
        ds_selected = await page.evaluate("""async () => {
            const root = document.querySelector("[data-testid='apply-drawer']") || document;
            const divs = Array.from(root.querySelectorAll("div[name^='questions.']")).filter(d => d.offsetParent !== null);
            const results = [];
            for (const d of divs) {
                d.scrollIntoView({ block: 'center' });
                const qText = (d.closest('fieldset, [class*="Field"], div')?.innerText || '').toLowerCase();
                d.click();
                await new Promise(r => setTimeout(r, 350));
                const opts = Array.from(root.querySelectorAll("[role='listbox'] [role='option'], [role='option']")).filter(o => o.offsetParent !== null);
                if (opts.length > 0) {
                    const texts = opts.map(o => o.innerText.trim());
                    let chosen = null;
                    const findOpt = (keywords) => opts.find(o => keywords.some(k => o.innerText.toLowerCase().includes(k)));
                    
                    if (texts.some(t => t.includes('ECE'))) {
                        chosen = opts.find(o => o.innerText.trim() === 'ECE') || findOpt(['ece']);
                    } else if (texts.some(t => t.includes('C2') || t.includes('C1'))) {
                        chosen = findOpt(['c1', 'fluent', 'avancé', 'c2', 'bilingue']);
                    } else if (texts.some(t => t.toLowerCase().includes('cdi') || t.toLowerCase().includes('full-time') || t.toLowerCase().includes('temps plein'))) {
                        chosen = findOpt(['cdi', 'full-time', 'full time', 'temps plein']);
                    } else if (texts.some(t => t.includes('Bachelor') || t.includes('Master'))) {
                        chosen = findOpt(['bachelor', 'master', 'ingénieur']);
                    } else if (texts.some(t => ['no', 'non'].includes(t.toLowerCase())) && texts.some(t => ['yes', 'oui'].includes(t.toLowerCase()))) {
                        const wantNo = ['rqth', 'handicap', 'disability', 'sponsor', 'aménagement', 'accommodation', 'require a visa'].some(k => qText.includes(k));
                        chosen = opts.find(o => (wantNo ? ['no', 'non'] : ['yes', 'oui']).includes(o.innerText.trim().toLowerCase())) || opts[0];
                    } else if (texts.some(t => t.toLowerCase().includes('réseaux sociaux') || t.toLowerCase().includes('linkedin'))) {
                        chosen = findOpt(['linkedin', 'réseaux sociaux', 'site web']);
                    }
                    if (!chosen) chosen = opts[0];
                    const chosenText = chosen.innerText.trim();
                    chosen.click();
                    results.push(chosenText);
                    await new Promise(r => setTimeout(r, 250));
                }
            }
            return results;
        }""")
        if ds_selected:
            print(f"  -> {len(ds_selected)} listes déroulantes spécifiques complétées: {ds_selected}", flush=True)
    except Exception as e:
        print(f"  Erreur listes déroulantes Downshift: {e}", flush=True)

    # 11. Radios personnalisées dans questions (input[type='radio'][name^='questions.'])
    try:
        await page.evaluate("""() => {
            const radios = Array.from(document.querySelectorAll("input[type='radio'][name^='questions.']"));
            const names = new Set(radios.map(r => r.name));
            for (const n of names) {
                const grp = radios.filter(r => r.name === n);
                if (!grp.some(r => r.checked)) {
                    grp[0].click();
                }
            }
        }""")
    except Exception:
        pass

    # 12. Lettre de motivation
    if cover_letter_text:
        try:
            cl = page.locator("textarea[name='coverLetter'], textarea:not([name^='questions.'])").first
            if await cl.count() > 0 and await cl.is_visible():
                val = await cl.input_value()
                if not val:
                    await cl.fill(cover_letter_text)
                    print("  -> Lettre de motivation insérée", flush=True)
        except Exception:
            pass

    # 13. Consentement RGPD ([data-testid='apply-form-consent'])
    try:
        checked = await page.evaluate("""() => {
            const root = document.querySelector("[data-testid='apply-drawer']") || document;
            const cb = root.querySelector("input[data-testid='apply-form-consent'], [data-testid='apply-form-consent'] input[type='checkbox'], input[name='consent']");
            if (cb) {
                if (!cb.checked && cb.getAttribute('aria-checked') !== 'true') {
                    cb.scrollIntoView({ block: 'center' });
                    cb.click();
                }
                return !!cb.checked || cb.getAttribute('aria-checked') === 'true';
            }
            const wrap = root.querySelector("[data-testid='apply-form-consent']");
            if (wrap) {
                wrap.scrollIntoView({ block: 'center' });
                if (wrap.getAttribute('aria-checked') !== 'true') wrap.click();
                return true;
            }
            return false;
        }""")
        print(f"  -> Consentement RGPD coché (DOM): {checked}", flush=True)
    except Exception as e:
        print(f"  Erreur consentement: {e}", flush=True)

    await asyncio.sleep(1.5)

    # 14. Soumission automatique via [data-testid='apply-form-submit']
    print("🚀 [SUBMIT] Déclenchement automatique de la soumission via [data-testid='apply-form-submit']...", flush=True)
    try:
        clicked = await page.evaluate("""() => {
            const root = document.querySelector("[data-testid='apply-drawer']") || document;
            const btn = root.querySelector("[data-testid='apply-form-submit']")
                || Array.from(root.querySelectorAll('button')).find(b => /envoyer ma candidature|send my application|submit application|apply now/i.test((b.innerText || '').trim()));
            if (btn && !btn.disabled) {
                btn.scrollIntoView({ block: 'center' });
                btn.click();
                return true;
            }
            return false;
        }""")
        if clicked:
            print("  -> Clic sur submit effectué avec succès (DOM) !", flush=True)
            return True
        submit_btn = page.locator("[data-testid='apply-form-submit'], button:has-text('Envoyer ma candidature'), button:has-text('Send my application'), button:has-text('Apply')").first
        if await submit_btn.count() > 0 and await submit_btn.is_visible() and await submit_btn.is_enabled():
            await submit_btn.click(force=True)
            print("  -> Clic sur submit effectué avec succès !", flush=True)
            return True
        print("  ⚠️ Bouton submit introuvable, masqué ou désactivé.", flush=True)
        return False
    except Exception as e:
        print(f"  Erreur clic envoi: {e}", flush=True)
        return False
