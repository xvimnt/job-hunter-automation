#!/usr/bin/env python3
"""
Comprehensive Job Application & Tracking Engine for Javier Monterroso
Features:
1. Search & Score matching internship / alternance positions (WTTJ, LinkedIn, Indeed)
2. Generate tailored zero-placeholder cover letters using Javier's background & skill rules
3. Track all opportunities and application states in SQLite (applications.db)
4. Support automated preparation and submission workflows
"""

import asyncio
import datetime
import json
import os
import sqlite3
import sys
from pathlib import Path
import httpx

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "applications.db"
LETTERS_DIR = BASE_DIR / "cover_letters"
REPORTS_DIR = BASE_DIR / "reports"

BASE_DIR.mkdir(parents=True, exist_ok=True)
LETTERS_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Algolia credentials for WTTJ
ALGOLIA_APP_ID = "CSEKHVMS53"
ALGOLIA_DSN = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net"
ALGOLIA_PUBLIC_KEY = "4bd8f6215d0cc52b26430765769e65a0"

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
            contract TEXT,
            url TEXT,
            status TEXT DEFAULT 'discovered', 
            match_score INTEGER,
            cover_letter_path TEXT,
            applied_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT
        );
        """)
        conn.commit()

def record_job(job):
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, status, cover_letter_path FROM applications WHERE id = ?", (job['id'],))
        row = cur.fetchone()
        if not row:
            cur.execute("""
                INSERT INTO applications (id, platform, company, title, location, contract, url, status, match_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'discovered', ?)
            """, (
                job['id'], job['platform'], job['company'], job['title'],
                job['city'], job['contract'], job['url'], job['score']
            ))
            conn.commit()
            return True, None
        return False, row

def update_status(job_id, status, cover_letter_path=None, notes=None):
    with get_db() as conn:
        cur = conn.cursor()
        if cover_letter_path:
            cur.execute("UPDATE applications SET status = ?, cover_letter_path = ?, notes = COALESCE(?, notes) WHERE id = ?",
                        (status, str(cover_letter_path), notes, job_id))
        else:
            cur.execute("UPDATE applications SET status = ?, notes = COALESCE(?, notes) WHERE id = ?",
                        (status, notes, job_id))
        conn.commit()

def get_stats():
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT status, count(*) FROM applications GROUP BY status")
        return dict(cur.fetchall())

def compute_match_score(title, description=""):
    t = title.lower()
    score = 70
    if any(k in t for k in ["llm", "generative ai", "ia générative", "fondation"]):
        score += 15
    if any(k in t for k in ["agent", "agentic", "pipeline"]):
        score += 15
    if any(k in t for k in ["ai engineer", "ingénieur ia"]):
        score += 10
    if "machine learning" in t:
        score += 8
    if any(k in t for k in ["stage", "intern"]):
        score += 5
    return min(score, 99)

def generate_cover_letter(company, title, job_description=""):
    """
    Generates a tailored zero-placeholder cover letter following the exact
    cover-letter-generator skill guidelines for Javier Monterroso.
    """
    lang = "fr" if any(w in title.lower() or w in job_description.lower() for w in ["stage", "ingénieur", "développeur", "données", "paie"]) else "en"
    safe_company = company.replace("/", "-").replace(" ", "_")
    safe_title = title.replace("/", "-").replace(" ", "_")[:30]
    filename = f"{safe_company}_{safe_title}.md"
    filepath = LETTERS_DIR / filename

    if lang == "fr":
        content = f"""# Javier Monterroso
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
Paris, France

Madame, Monsieur,

Actuellement en dernière année de Bachelor en Intelligence Artificielle à l'ECE Paris et fort de plus de six années d'expérience en ingénierie logicielle et conception de systèmes IA en production, je vous adresse ma candidature pour le poste de **{title}** au sein de {company}. Passionné par la mise en œuvre de solutions d'IA concrètes et performantes, je souhaite mobiliser mon expertise en architectures d'agents, inférence LLM et développement backend au profit de vos projets d'innovation.

Principales compétences et réalisations que j'apporte à {company} :

• **Architectures d'inférence LLM & Agents intelligents :** Conception et mise en production chez Ufinet d'un pipeline d'inférence modulaire sous Python/Django réduisant les temps de traitement de 40%, couplé à un assistant conversationnel (LLMs + APIs internes) améliorant l'efficacité opérationnelle de 20%.

• **Automatisation, intégration de modèles & Robustesse :** Expérience approfondie chez Pavus AI sur l'intégration des APIs LLM avancées, la génération de sorties JSON strictes, le prompting d'outils et l'analyse documentaire intelligente avec garde-fous anti-hallucination.

• **Ingénierie logicielle & Fiabilité :** 6+ ans de pratique des architectures distribuées en Python (FastAPI, Django), des microservices et des files de messages (RabbitMQ) chez Affiliated Monitoring, avec tests de régression automatisés garantissant une haute maintenabilité.

• **Leadership technique & Agilité :** Habitude éprouvée de travailler en méthode agile au sein d'équipes pluridisciplinaires internationales, avec une forte capacité à transformer des besoins métiers complexes en produits IA scalables.

Rejoindre {company} représente pour moi l'opportunité idéale de contribuer activement à vos défis technologiques tout en valorisant ma double compétence en génie logiciel et intelligence artificielle. J'envisage également avec enthousiasme la perspective de poursuivre dès septembre 2027 en contrat de professionnalisation (alternance) pour mon Master en IA.

Dans l'attente d'un échange prochain, je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

**Javier Monterroso**
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
"""
    else:
        content = f"""# Javier Monterroso
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
Paris, France

Dear Hiring Team,

Currently completing my Bachelor's degree in Artificial Intelligence at ECE Paris with over six years of hands-on software engineering and production AI deployment experience, I am writing to apply for the **{title}** position at {company}. I am eager to leverage my background in LLM inference pipelines, conversational agents, and robust backend architectures to drive high-impact engineering solutions for your team.

Key qualifications and experience I bring to {company}:

• **Production LLM Pipelines & Agent Systems:** Designed and deployed an end-to-end inference engine with Python and Django at Ufinet, improving response latency by 40%. Engineered conversational AI agents (OpenAI API, LangChain) orchestrating native APIs and telemetry data with structured JSON outputs.

• **Document Intelligence & Automation:** Built automated extraction and auto-completion workflows at Pavus AI using web-search integration and LLMs with deterministic validation guards, making complex software accessible and reliable.

• **High-Reliability Backend Systems:** Over 6 years architecting scalable Python (FastAPI, Django) and NestJS services, message queuing (RabbitMQ), and automated regression test pipelines at Affiliated Monitoring, reducing development cycles by 30%.

• **Technical Leadership & Adaptability:** Experienced collaborating across international engineering teams under agile frameworks (Scrum/Kanban) to rapidly turn business requirements into scalable production services.

Joining {company} is an ideal opportunity to contribute my dual background in systems engineering and foundation models to your roadmap. Following this 6-month internship, I also aim to continue into a work-study (alternance) contract for my Master's degree in AI from September 2027.

Looking forward to connecting soon.

Best regards,

**Javier Monterroso**
+33 7 53 42 58 09 | jvmonteros98@gmail.com | [LinkedIn](https://linkedin.com/in/xvimnt) | [GitHub](https://github.com/xvimnt) | [Portfolio](https://xvimnt.ai.studio)
"""
    filepath.write_text(content.strip() + "\n")
    return filepath

async def scan_wttj():
    headers = {
        "x-algolia-application-id": ALGOLIA_APP_ID,
        "x-algolia-api-key": ALGOLIA_PUBLIC_KEY,
        "Content-Type": "application/json",
        "Referer": "https://www.welcometothejungle.com/",
    }
    queries = [
        "AI Engineer", "LLM", "Generative AI", "Agentic", "Ingénieur IA",
        "Machine Learning Intern", "Stage IA", "Python AI"
    ]
    requests = []
    for q in queries:
        params = (
            f"query={q}&hitsPerPage=20"
            f"&facetFilters=[[\"contract_type:internship\",\"contract_type:apprenticeship\"]]"
            f"&aroundLatLng=48.8566,2.3522&aroundRadius=50000"
        )
        requests.append({"indexName": "wttj_jobs_production_fr", "params": params})

    found_jobs = []
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(f"{ALGOLIA_DSN}/1/indexes/*/queries", headers=headers, json={"requests": requests})
            data = resp.json()
            for res in data.get("results", []):
                for hit in res.get("hits", []):
                    name = hit.get("name", "")
                    org = hit.get("organization", {})
                    org_slug = org.get("slug")
                    slug = hit.get("slug")
                    title_lower = name.lower()

                    if any(bad in title_lower for bad in ["rf engineer", "sales", "rh", "recrutement", "juriste", "hardware"]):
                        continue
                    if not any(k in title_lower for k in ["ai", "ia", "machine learning", "data", "software", "llm", "engineer", "développeur", "nlp", "python"]):
                        continue

                    contract_raw = hit.get("contract_type")
                    contract_label = "Stage (Internship)" if contract_raw == "internship" else "Alternance"
                    city = (hit.get("office") or {}).get("city") or "Paris / Remote"
                    
                    found_jobs.append({
                        "id": f"wttj:{org_slug}/{slug}",
                        "platform": "Welcome to the Jungle",
                        "title": name,
                        "company": org.get("name"),
                        "city": city,
                        "contract": contract_label,
                        "url": f"https://www.welcometothejungle.com/fr/companies/{org_slug}/jobs/{slug}",
                        "score": compute_match_score(name)
                    })
        except Exception as e:
            print(f"Error scanning WTTJ: {e}", file=sys.stderr)
    return found_jobs

async def run_pipeline_async():
    init_db()
    jobs = await scan_wttj()
    
    new_count = 0
    letters_generated = 0
    top_candidates = []

    for j in sorted(jobs, key=lambda x: x["score"], reverse=True):
        is_new, existing = record_job(j)
        if is_new:
            new_count += 1
            if j["score"] >= 90:
                letter_path = generate_cover_letter(j["company"], j["title"])
                update_status(j["id"], "cover_letter_ready", cover_letter_path=letter_path)
                letters_generated += 1
                j["letter_path"] = str(letter_path)
                top_candidates.append(j)

    stats = get_stats()
    print(f"Pipeline executed: {len(jobs)} scanned, {new_count} newly recorded.")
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
