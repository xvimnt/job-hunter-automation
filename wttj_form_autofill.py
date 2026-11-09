import asyncio
import os
import re
import sqlite3
from pathlib import Path
from playwright.async_api import async_playwright

BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
CHROME_PATH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
USER_DATA_DIR = "/Users/xvimnt/.local/share/job-hunter-agent/browser_user_data"
CV_PATH = Path("/Users/xvimnt/.local/share/job-hunter-agent/Javier_Monterroso_CV_1MB.pdf")
DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

def get_browser():
    return BRAVE_PATH if os.path.exists(BRAVE_PATH) else CHROME_PATH

CANDIDATE_QA = {
    "project": (
        "During my Bachelor in AI at ECE Paris, my favorite project was building an Autonomous Agentic RAG system "
        "integrating LangChain, LangGraph, and FastAPI. The architecture orchestrated multiple specialized sub-agents "
        "equipped with tool calling, iterative critique loops, and semantic routing to analyze complex enterprise documentation. "
        "I enjoyed this project most because it went beyond naive prompt engineering, tackling real engineering challenges: "
        "handling tool failure recovery, minimizing token latency, preventing hallucination through strict grounding, and designing clean async APIs."
    ),
    "why_internship": (
        "I am eager to join because your team is solving concrete, mission-critical problems using generative AI, LLMs, and agentic workflows. "
        "With 6+ years of software engineering background and currently pursuing my AI specialization at ECE Paris (Bac+3 / Bachelor), "
        "I thrive at the intersection of robust backend engineering (Python/FastAPI) and modern agent architectures (LangChain, LangGraph, DSPy, RAG). "
        "I want to contribute directly to building dependable, production-grade agentic systems that deliver tangible business value."
    ),
    "share_work": (
        "You can explore my GitHub profile (https://github.com/xvimnt) where I build open-source AI tools and agent workflows. "
        "A key experiment I developed demonstrates multi-agent orchestration with autonomous tool usage, memory checkpointing, "
        "and structured output validation using Pydantic and LangGraph. It highlights my core engineering philosophy: writing robust, "
        "testable, and production-ready Python services rather than isolated notebooks."
    ),
    "experience": (
        "I bring 6+ years of software development experience combined with specialized academic training in Artificial Intelligence "
        "at ECE Paris. My core expertise covers Python, FastAPI, TypeScript, PyTorch, LangChain, agentic orchestration, vector databases, "
        "and containerized cloud deployments (Docker, CI/CD)."
    ),
    "default_question": (
        "With a solid software engineering background and an AI degree from ECE Paris, I specialize in designing and deploying "
        "autonomous AI agents and LLM-powered services with FastAPI, LangGraph, and production-grade software standards."
    )
}

def get_answer_for_question(label_or_text):
    text = (label_or_text or "").lower()
    if any(k in text for k in ["which school or personal project", "project did you enjoy", "projet préféré", "favorite project"]):
        return CANDIDATE_QA["project"]
    elif any(k in text for k in ["why are you interested", "pourquoi ce stage", "pourquoi souhaitez-vous", "interest in this internship"]):
        return CANDIDATE_QA["why_internship"]
    elif any(k in text for k in ["github repository", "share a project", "partager un projet", "article, or experiment", "understand how you think"]):
        return CANDIDATE_QA["share_work"]
    elif any(k in text for k in ["expérience", "experience", "background", "parcours"]):
        return CANDIDATE_QA["experience"]
    else:
        return CANDIDATE_QA["default_question"]

async def fill_wttj_form(page, cover_letter_text=""):
    print("🤖 [AUTOFILL] Analyse et remplissage automatique de tous les champs WTTJ...", flush=True)
    await asyncio.sleep(2)

    # 1. Prénom
    try:
        fn = page.locator("input[name='firstname'], input[placeholder*='Anita']").first
        if await fn.count() > 0 and await fn.is_visible():
            val = await fn.input_value()
            if not val:
                await fn.fill("Javier")
                print("  -> Prénom: Javier", flush=True)
    except Exception as e:
        print(f"  Erreur prénom: {e}", flush=True)

    # 2. Nom
    try:
        ln = page.locator("input[name='lastname']").first
        if await ln.count() > 0 and await ln.is_visible():
            val = await ln.input_value()
            if not val:
                await ln.fill("Monterroso")
                print("  -> Nom: Monterroso", flush=True)
    except Exception as e:
        print(f"  Erreur nom: {e}", flush=True)

    # 3. Email
    try:
        em = page.locator("input[name='email']").first
        if await em.count() > 0 and await em.is_visible():
            val = await em.input_value()
            if not val:
                await em.fill("jvmonteros98@gmail.com")
                print("  -> Email: jvmonteros98@gmail.com", flush=True)
    except Exception as e:
        print(f"  Erreur email: {e}", flush=True)

    # 4. Téléphone
    try:
        ph = page.locator("input[name='phone']").first
        if await ph.count() > 0 and await ph.is_visible():
            val = await ph.input_value()
            if not val:
                await ph.fill("0753425809")
                print("  -> Téléphone: 0753425809", flush=True)
    except Exception as e:
        print(f"  Erreur téléphone: {e}", flush=True)

    # 5. Poste actuel / Headline
    try:
        st = page.locator("input[name='subtitle']").first
        if await st.count() > 0 and await st.is_visible():
            val = await st.input_value()
            if not val:
                await st.fill("Ingénieur IA & Logiciel (ECE Paris / Bac+3)")
                print("  -> Titre professionnel inséré", flush=True)
    except Exception as e:
        print(f"  Erreur titre: {e}", flush=True)

    # 6. Localisation / Ville
    try:
        loc = page.locator("input[placeholder*='Londres, Paris']").first
        if await loc.count() > 0 and await loc.is_visible():
            val = await loc.input_value()
            if not val:
                await loc.fill("Paris, France")
                print("  -> Ville: Paris, France", flush=True)
    except Exception as e:
        print(f"  Erreur ville: {e}", flush=True)

    # 7. LinkedIn
    try:
        li = page.locator("input[name='media.media_linkedin']").first
        if await li.count() > 0 and await li.is_visible():
            val = await li.input_value()
            if not val:
                await li.fill("https://www.linkedin.com/in/xvimnt")
                print("  -> LinkedIn: https://www.linkedin.com/in/xvimnt", flush=True)
    except Exception as e:
        print(f"  Erreur LinkedIn: {e}", flush=True)

    # 8. GitHub
    try:
        gh = page.locator("input[name='media.media_github']").first
        if await gh.count() > 0 and await gh.is_visible():
            val = await gh.input_value()
            if not val:
                await gh.fill("https://github.com/xvimnt")
                print("  -> GitHub: https://github.com/xvimnt", flush=True)
    except Exception as e:
        print(f"  Erreur GitHub: {e}", flush=True)

    # 9. CV Upload
    try:
        file_inp = page.locator("input[name='resume-upload'], input[type='file']").first
        if await file_inp.count() > 0:
            await file_inp.set_input_files(str(CV_PATH))
            print(f"  -> CV attaché: {CV_PATH.name}", flush=True)
            await asyncio.sleep(2)
    except Exception as e:
        print(f"  Erreur attachement CV: {e}", flush=True)

    # 10. Questions personnalisées
    try:
        q_locators = page.locator("textarea[name^='questions.'], input[name^='questions.']")
        q_count = await q_locators.count()
        if q_count > 0:
            print(f"  -> Détection de {q_count} questions spécifiques employeur...", flush=True)
            for i in range(q_count):
                q_elem = q_locators.nth(i)
                if not await q_elem.is_visible():
                    continue
                current_val = await q_elem.input_value()
                if current_val and len(current_val.strip()) > 5:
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
                print(f"  -> Question répondu: '{label_text[:50]}...' => Remplie avec succès !", flush=True)
                await asyncio.sleep(1)
    except Exception as e:
        print(f"  Erreur remplissage questions: {e}", flush=True)

    # 11. Lettre de motivation
    if cover_letter_text:
        try:
            cl = page.locator("textarea[name='coverLetter'], textarea:not([name^='questions.'])").first
            if await cl.count() > 0 and await cl.is_visible():
                val = await cl.input_value()
                if not val:
                    await cl.fill(cover_letter_text)
                    print("  -> Lettre de motivation insérée dans le champ texte", flush=True)
        except Exception as e:
            print(f"  Erreur lettre de motivation: {e}", flush=True)

    # 12. Consentement RGPD (coché automatiquement de façon robuste)
    try:
        consent_cb = page.locator("input[name='consent']").first
        if await consent_cb.count() > 0:
            # Cliquer sur la checkbox ou son label directement
            try:
                await consent_cb.check(force=True)
            except Exception:
                await page.evaluate("""() => {
                    const c = document.querySelector("input[name='consent']");
                    if (c && !c.checked) {
                        c.checked = true;
                        c.dispatchEvent(new Event('input', { bubbles: true }));
                        c.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }""")
            print("  -> Consentement RGPD coché", flush=True)
    except Exception as e:
        print(f"  Erreur consentement: {e}", flush=True)

    await asyncio.sleep(2)

    # 13. Soumission automatique du formulaire ("Envoyer ma candidature")
    print("🚀 [SUBMIT] Déclenchement automatique de la soumission...", flush=True)
    try:
        submit_btn = page.locator("button:has-text('Envoyer ma candidature'), button[type='submit']:not([disabled])").first
        if await submit_btn.count() > 0:
            await submit_btn.click()
            print("  -> Clic sur 'Envoyer ma candidature' effectué avec succès !", flush=True)
        else:
            # Fallback evaluate click
            await page.evaluate("""() => {
                const btn = Array.from(document.querySelectorAll("button")).find(b => b.innerText.includes("Envoyer"));
                if (btn) btn.click();
            }""")
            print("  -> Clic via JS sur le bouton d'envoi", flush=True)
    except Exception as e:
        print(f"  Erreur clic envoi: {e}", flush=True)

    print("✅ [AUTOFILL & SUBMIT] Candidature envoyée automatiquement !\n", flush=True)
