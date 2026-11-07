#!/usr/bin/env python3
"""
Autonomous Multi-Platform Internship Finder for Javier Monterroso
Target: AI Engineering / LLM / Machine Learning / Python internships in Paris or Remote
Platforms: Welcome to the Jungle (WTTJ), LinkedIn, Indeed
"""

import asyncio
import datetime
import json
import os
from pathlib import Path
import httpx

DATA_DIR = Path.home() / ".local" / "share" / "job-hunter-agent"
REPORTS_DIR = DATA_DIR / "reports"
SEEN_FILE = DATA_DIR / "seen_jobs.json"

# Algolia Credentials for WTTJ
ALGOLIA_APP_ID = "CSEKHVMS53"
ALGOLIA_DSN = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net"
ALGOLIA_PUBLIC_KEY = "4bd8f6215d0cc52b26430765769e65a0"

TARGET_KEYWORDS = [
    "AI Engineer",
    "LLM",
    "Generative AI",
    "Agentic",
    "Machine Learning Intern",
    "Ingénieur IA",
    "Stage IA",
    "Python AI",
    "LangChain"
]

def load_seen():
    if SEEN_FILE.exists():
        try:
            return set(json.loads(SEEN_FILE.read_text()))
        except Exception:
            return set()
    return set()

def save_seen(seen):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps(list(seen), indent=2))

async def search_wttj():
    headers = {
        "x-algolia-application-id": ALGOLIA_APP_ID,
        "x-algolia-api-key": ALGOLIA_PUBLIC_KEY,
        "Content-Type": "application/json",
        "Referer": "https://www.welcometothejungle.com/",
    }
    requests = []
    for q in TARGET_KEYWORDS:
        # Paris area + Remote internships & alternances
        params = (
            f"query={q}&hitsPerPage=20"
            f"&facetFilters=[[\"contract_type:internship\",\"contract_type:apprenticeship\"]]"
            f"&aroundLatLng=48.8566,2.3522&aroundRadius=50000"
        )
        requests.append({"indexName": "wttj_jobs_production_fr", "params": params})

    results = []
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(f"{ALGOLIA_DSN}/1/indexes/*/queries", headers=headers, json={"requests": requests})
            data = resp.json()
            for res in data.get("results", []):
                for hit in res.get("hits", []):
                    slug = hit.get("slug")
                    name = hit.get("name", "")
                    org = hit.get("organization", {})
                    org_slug = org.get("slug")
                    title_lower = name.lower()
                    
                    # Basic noise exclusion
                    if any(bad in title_lower for bad in ["rf engineer", "sales", "rh", "recrutement", "juriste", "hardware", "account manager"]):
                        continue
                    if not any(k in title_lower for k in ["ai", "ia", "machine learning", "data", "software", "llm", "engineer", "développeur", "nlp", "python"]):
                        continue

                    contract_raw = hit.get("contract_type")
                    contract_label = "Stage (Internship)" if contract_raw == "internship" else "Alternance"
                    city = (hit.get("office") or {}).get("city") or "Paris / Remote"
                    
                    results.append({
                        "id": f"wttj:{org_slug}/{slug}",
                        "platform": "Welcome to the Jungle",
                        "title": name,
                        "company": org.get("name"),
                        "city": city,
                        "contract": contract_label,
                        "url": f"https://www.welcometothejungle.com/fr/companies/{org_slug}/jobs/{slug}",
                        "published_at": hit.get("published_at")
                    })
        except Exception as e:
            print(f"[Error WTTJ]: {e}")
    return results

def compute_match_score(job):
    title = job["title"].lower()
    score = 70
    if "llm" in title or "generative ai" in title or "ia générative" in title:
        score += 15
    if "agent" in title or "agentic" in title:
        score += 15
    if "ai engineer" in title or "ingénieur ia" in title:
        score += 10
    if "machine learning" in title:
        score += 8
    if "intern" in title or "stage" in title:
        score += 5
    return min(score, 99)

def generate_report(new_jobs):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    report_file = REPORTS_DIR / f"weekly_internships_{today}.md"

    # Sort by match score
    for j in new_jobs:
        j["score"] = compute_match_score(j)
    sorted_jobs = sorted(new_jobs, key=lambda x: x["score"], reverse=True)

    lines = [
        f"# 🎯 Javier Monterroso - Weekly Internship Digest ({today})",
        "",
        "> Targeted for **AI Engineering (LLM & Machine Learning)** | Paris & Remote | 6-Month Internship (April 2027) & Alternance.",
        "",
        f"**Found {len(sorted_jobs)} matching opportunities this week.**",
        "",
        "---",
        ""
    ]

    for j in sorted_jobs:
        lines.append(f"### [{j['score']}% Match] {j['title']} @ {j['company']}")
        lines.append(f"- **Platform:** {j['platform']}")
        lines.append(f"- **Contract:** {j['contract']}")
        lines.append(f"- **Location:** {j['city']}")
        lines.append(f"- **Link:** [{j['title']}]({j['url']})")
        lines.append("")

    content = "\n".join(lines)
    report_file.write_text(content)
    return report_file, sorted_jobs

async def main():
    seen = load_seen()
    all_jobs = []

    # 1. WTTJ
    wttj_jobs = await search_wttj()
    all_jobs.extend(wttj_jobs)

    # Filter unseen
    new_jobs = []
    for job in all_jobs:
        if job["id"] not in seen:
            seen.add(job["id"])
            new_jobs.append(job)

    save_seen(seen)
    report_file, sorted_jobs = generate_report(new_jobs if new_jobs else all_jobs)
    print(f"Report generated: {report_file} ({len(sorted_jobs)} opportunities)")
    return report_file, sorted_jobs

if __name__ == "__main__":
    asyncio.run(main())
