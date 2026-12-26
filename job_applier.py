#!/usr/bin/env python3
"""
Comprehensive Job Application & Tracking Engine for Javier Monterroso
Focused on CDI (Full-Time) Senior Full-Stack & AI Engineer positions.
Features:
1. Search & Score matching CDI roles posted in the last 24h (WTTJ, LinkedIn, Indeed, HelloWork),
   prioritizing English-speaking companies and French startups needing Full-Stack + AI engineers.
2. Generate tailored zero-placeholder cover letters aligned with Javier_Monterroso_CV_2027.pdf.
3. Track all opportunities and application states in SQLite (applications.db).
4. Support automated preparation and submission workflows.
"""

import asyncio
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("JOB_HUNTER_DB_PATH", str(BASE_DIR / "applications.db")))
LETTERS_DIR = Path(os.environ.get("JOB_HUNTER_LETTERS_DIR", str(BASE_DIR / "cover_letters")))
REPORTS_DIR = BASE_DIR / "reports"

BASE_DIR.mkdir(parents=True, exist_ok=True)
LETTERS_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

from multi_platform_hunter import scrape_all_portals


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY,
            platform TEXT,
            company TEXT,
            title TEXT,
            location TEXT,
            url TEXT,
            status TEXT DEFAULT 'discovered',
            match_score INTEGER,
            cover_letter_path TEXT,
            applied_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT,
            contract TEXT
        );
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS ats_automations (
            domain TEXT PRIMARY KEY,
            name TEXT,
            handler_script TEXT,
            supported_platforms TEXT,
            last_success TIMESTAMP,
            success_count INTEGER DEFAULT 0,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        conn.commit()


def record_job(job):
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, status, cover_letter_path FROM applications WHERE id = ?", (job["id"],))
        row = cur.fetchone()
        if not row:
            tags = job.get("tags") or ""
            notes = f"tags:{tags}" if tags else None
            cur.execute("""
                INSERT INTO applications (id, platform, company, title, location, contract, url, status, match_score, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'discovered', ?, ?)
            """, (
                job["id"], job["platform"], job["company"], job["title"],
                job["city"], job.get("contract", "CDI"), job["url"], job["score"], notes
            ))
            conn.commit()
            return True, None
        return False, row


def update_status(job_id, status, cover_letter_path=None, notes=None):
    with get_db() as conn:
        cur = conn.cursor()
        if cover_letter_path:
            cur.execute(
                "UPDATE applications SET status = ?, cover_letter_path = ?, notes = COALESCE(?, notes) WHERE id = ?",
                (status, str(cover_letter_path), notes, job_id),
            )
        else:
            cur.execute(
                "UPDATE applications SET status = ?, notes = COALESCE(?, notes) WHERE id = ?",
                (status, notes, job_id),
            )
        conn.commit()


def get_stats():
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT status, count(*) FROM applications GROUP BY status")
        return dict(cur.fetchall())


def compute_match_score(title, description="", tags="", language=""):
    t = (title or "").lower()
    d = (description or "").lower()
    combined = f"{t} {d}"
    score = 65

    has_fullstack = any(k in combined for k in [
        "full stack", "full-stack", "fullstack", "product engineer",
        "next.js", "nextjs", "react", "typescript", "nestjs", "node.js",
    ])
    has_ai = any(k in combined for k in [
        "llm", "langchain", "agent", "agentic", "genai", "gen ai",
        "generative ai", "ia générative", "openai", "rag", "applied ai",
        "ai engineer", "ingénieur ia", "machine learning", " ai ", " ia ",
    ])

    if has_fullstack and has_ai:
        score += 22
    elif has_ai:
        score += 14
    elif has_fullstack:
        score += 12

    if any(k in combined for k in ["python", "fastapi", "django"]):
        score += 6
    if any(k in combined for k in ["senior", "founding", "lead"]):
        score += 5
    if any(k in combined for k in ["ui/ux", "ux", "figma", "tailwind"]):
        score += 3

    # Prioritize English-speaking companies and French startups
    tag_set = set((tags or "").split(","))
    if (language or "").lower() == "en" or "english" in tag_set:
        score += 6
    if "startup" in tag_set:
        score += 6

    return min(score, 99)


def _detect_language(title, job_description="", language=""):
    if (language or "").lower() == "en":
        return "en"
    if (language or "").lower() == "fr":
        return "fr"
    text = f"{title} {job_description}".lower()
    fr_markers = ["ingénieur", "développeur", "h/f", "f/h", "données", "intelligence artificielle", "cdi"]
    if any(w in text for w in fr_markers):
        return "fr"
    return "en"


def generate_cover_letter(company, title, job_description="", language=""):
    """
    Generates a tailored zero-placeholder cover letter aligned with
    Javier_Monterroso_CV_2027.pdf (Senior Full-Stack & AI Engineer · LLM Systems · UI/UX).
    """
    lang = _detect_language(title, job_description, language)
    safe_company = "".join(c for c in company.replace("/", "-").replace(" ", "_") if c.isalnum() or c in "_-&()")
    safe_title = "".join(c for c in title.replace("/", "-").replace(" ", "_") if c.isalnum() or c in "_-&()")[:30]
    filename = f"{safe_company}_{safe_title}.md"
    filepath = LETTERS_DIR / filename

    if lang == "fr":
        content = f"""# Javier Monterroso
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
Paris, France

Madame, Monsieur,

Ingénieur Senior Full-Stack & IA avec plus de 6 ans d'expérience en production — dont plus d'un an à concevoir et déployer des systèmes LLM (agents conversationnels, pipelines d'inférence JSON structurés, LangChain) pour des clients aux États-Unis, en Espagne et en Amérique latine — je vous adresse ma candidature pour le poste de **{title}** en CDI au sein de {company}.

Ce que j'apporte à {company} :

• **Systèmes LLM & Agents IA en production :** Chez Ufinet, conception d'un pipeline d'inférence hybride configurable en JSON (règles + raisonnement IA) exécuté des milliers de fois par jour (-40% de temps de réponse), d'un assistant conversationnel (+20% d'efficacité opérationnelle) et refonte modulaire d'une plateforme Django ML. Chez Pavus AI, intégration de l'API OpenAI + recherche web pour l'extraction PDF et l'auto-remplissage en JSON strict, ainsi qu'un agent LangChain connecté aux APIs natives.

• **Backend haute performance (Python & Node.js) :** Migration de services legacy vers des microservices FastAPI chez Affiliated Monitoring (-30% de latence API) et conception d'une API REST NestJS évolutive intégrée à Google Ads, Facebook et WhatsApp chez DxLatam. Solide maîtrise de Python, FastAPI, Django, Node.js, NestJS, TypeORM, RabbitMQ, PostgreSQL, MySQL et DynamoDB.

• **Frontend produit & UI/UX (TypeScript / Next.js) :** Livraison end-to-end d'interfaces Next.js, React et Tailwind CSS, ainsi que conception de cartes virtuelles temps réel générées par IA (SVG dynamiques) et refonte UI/UX complète (Figma, wireframes, prototypage) chez Mango Chango.

• **Culture startup & exécution internationale :** Expérience confirmée sur des plateformes critiques (UCLA Health, Farasi Software), mentorat technique, tests automatisés (Selenium/unit tests) et CI/CD au sein d'équipes agiles anglophones et francophones.

Basé à Paris et trilingue (anglais C1, français C1, espagnol natif), je suis disponible immédiatement en temps partiel ou freelance et à temps plein (CDI) à partir d'avril 2027. Rejoindre {company} serait pour moi l'opportunité idéale de contribuer rapidement à vos fonctionnalités IA de bout en bout.

Dans l'attente d'un échange prochain, je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

**Javier Monterroso**
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
"""
    else:
        content = f"""# Javier Monterroso
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
Paris, France

Dear Hiring Team,

I am a Senior Full-Stack & AI Engineer with 6+ years of production experience — including 1+ year shipping LLM-powered systems (conversational agents, structured JSON inference pipelines, LangChain) for clients across the USA, Spain, and Latin America. I am writing to apply for the **{title}** role at {company}.

What I bring to {company}:

• **Production LLM Systems & Conversational Agents:** At Ufinet, I architected a JSON-configurable hybrid inference pipeline (rule-based + AI reasoning) executed thousands of times daily on live network data (-40% response time), built a conversational AI assistant (+20% platform efficiency), and refactored a Django ML platform into modular AI components. At Pavus AI, I integrated OpenAI API + web search for reliable structured JSON extraction and built a LangChain agent connected to native API tools.

• **High-Performance Backend Engineering:** At Affiliated Monitoring, I migrated legacy backend services to modern FastAPI microservices (-30% API response times). At DxLatam, I designed a scalable NestJS REST API integrated with Google Ads, Facebook, and WhatsApp. Daily stack: Python, FastAPI, Django, Node.js, NestJS, TypeORM, RabbitMQ, PostgreSQL, MySQL, and DynamoDB.

• **Product-Driven Frontend & UI/UX:** I deliver end-to-end AI features with TypeScript, React, Next.js, and Tailwind CSS. At Mango Chango, I built a real-time virtual map using AI-generated dynamic SVG floor plans deployed in major US airports and led a complete UI/UX redesign (research, wireframes, Figma prototypes).

• **Shipping Fast in International Teams:** Proven delivery across UCLA Health and Farasi Software, combining CI/CD, automated testing (Selenium/unit tests), technical mentoring, and agile execution across distributed teams.

Based in Paris and fluent in English (C1), French (C1), and Spanish (Native), I am available part-time/contract immediately and full-time (CDI) from April 2027. I would love to discuss how I can help {company} ship reliable AI-powered products end-to-end.

Best regards,

**Javier Monterroso**
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
"""
    filepath.write_text(content.strip() + "\n", encoding="utf-8")
    return filepath


async def run_pipeline_async():
    init_db()
    jobs = await scrape_all_portals()

    new_count = 0
    letters_generated = 0
    top_candidates = []

    for j in jobs:
        j["score"] = compute_match_score(
            j.get("title", ""),
            j.get("description", ""),
            j.get("tags", ""),
            j.get("language", ""),
        )

    for j in sorted(jobs, key=lambda x: x["score"], reverse=True):
        is_new, existing = record_job(j)
        if is_new:
            new_count += 1
            if j["score"] >= 85:
                letter_path = generate_cover_letter(
                    j["company"], j["title"], j.get("description", ""), j.get("language", "")
                )
                update_status(j["id"], "cover_letter_ready", cover_letter_path=letter_path)
                letters_generated += 1
                j["letter_path"] = str(letter_path)
                top_candidates.append(j)

    stats = get_stats()
    print(f"Pipeline executed: {len(jobs)} scanned across all platforms (last 24h, CDI), {new_count} newly recorded.")
    print(f"Generated {letters_generated} tailored cover letters for top positions.")
    print(f"Database stats: {stats}")
    return top_candidates


def run_pipeline():
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        return asyncio.create_task(run_pipeline_async())
    else:
        return asyncio.run(run_pipeline_async())


if __name__ == "__main__":
    run_pipeline()
