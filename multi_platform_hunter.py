"""
Multi-Platform Scraping Connectors for Javier Monterroso's Job Hunter Agent.
Supports:
1. Welcome to the Jungle (via Algolia API)
2. LinkedIn (Guest Job Search via Playwright headless)
3. Indeed France (Headless Playwright with stealth user-agent)
4. HelloWork France (Playwright DOM extraction)
"""

import asyncio
import re
import sys
import urllib.parse
from typing import List, Dict, Any
import httpx
from playwright.async_api import Browser, async_playwright

# Common search queries
TARGET_KEYWORDS_EN = [
    "AI Engineer Intern",
    "Generative AI Intern",
    "LLM Intern",
    "Machine Learning Intern"
]

TARGET_KEYWORDS_FR = [
    "Stage IA",
    "Stage Intelligence Artificielle",
    "Stage LLM",
    "Stage Machine Learning",
    "Stage Ingénieur IA"
]

# Exclusion keywords to avoid irrelevant jobs
EXCLUDE_TERMS = [
    "rf engineer", "sales", "rh", "recrutement", "juriste", "hardware", 
    "account manager", "m&a", "artistique", "achat", "comptable", "avocat",
    "droit", "marketing digital", "bras droit"
]

# Inclusion terms for relevance
INCLUDE_TERMS = [
    "ai", "ia", "machine learning", "data", "software", "llm", "engineer",
    "ingénieur", "développeur", "nlp", "python", "agent", "deep learning",
    "fondation", "rag", "vision"
]

def is_relevant_job(title: str) -> bool:
    t = title.lower()
    if any(b in t for b in EXCLUDE_TERMS):
        return False
    return any(i in t for i in INCLUDE_TERMS)


# -------------------------------------------------------------
# 1. Welcome to the Jungle (Algolia API)
# -------------------------------------------------------------
ALGOLIA_APP_ID = "CSEKHVMS53"
ALGOLIA_DSN = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net"
ALGOLIA_PUBLIC_KEY = "4bd8f6215d0cc52b26430765769e65a0"

async def scrape_wttj() -> List[Dict[str, Any]]:
    print("[Discovery] Scanning Welcome to the Jungle...")
    headers = {
        "x-algolia-application-id": ALGOLIA_APP_ID,
        "x-algolia-api-key": ALGOLIA_PUBLIC_KEY,
        "Content-Type": "application/json",
        "Referer": "https://www.welcometothejungle.com/",
    }
    keywords = ["AI Engineer", "LLM", "Generative AI", "Agentic", "Stage IA", "Machine Learning Intern", "Ingénieur IA"]
    requests = []
    for q in keywords:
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
                    name = hit.get("name", "")
                    if not is_relevant_job(name):
                        continue
                    
                    org = hit.get("organization", {})
                    org_slug = org.get("slug")
                    slug = hit.get("slug")
                    contract_raw = hit.get("contract_type")
                    contract_label = "Stage (Internship)" if contract_raw == "internship" else "Alternance"
                    city = (hit.get("office") or {}).get("city") or "Paris / Remote"

                    results.append({
                        "id": f"wttj:{org_slug}/{slug}",
                        "platform": "Welcome to the Jungle",
                        "title": name,
                        "company": org.get("name") or org_slug,
                        "city": city,
                        "contract": contract_label,
                        "url": f"https://www.welcometothejungle.com/fr/companies/{org_slug}/jobs/{slug}"
                    })
        except Exception as e:
            print(f"[Error WTTJ]: {e}", file=sys.stderr)

    unique = {j["id"]: j for j in results}
    print(f"[Discovery] WTTJ found {len(unique)} opportunities.")
    return list(unique.values())


# -------------------------------------------------------------
# 2. LinkedIn Guest Jobs Search (Playwright)
# -------------------------------------------------------------
async def scrape_linkedin(browser: Browser) -> List[Dict[str, Any]]:
    print("[Discovery] Scanning LinkedIn...")
    page = await browser.new_page(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    results = []
    keywords = ["AI Engineer Intern", "Stage IA", "Stage LLM", "Stage Machine Learning", "Generative AI Intern"]

    for kw in keywords:
        encoded_kw = urllib.parse.quote(kw)
        url = f"https://www.linkedin.com/jobs/search?keywords={encoded_kw}&location=Paris%2C%20France&f_JT=I&f_TPR=r604800&position=1&pageNum=0"
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            await page.wait_for_timeout(2000)
            cards = await page.query_selector_all(".base-card, .job-search-card")
            for card in cards:
                title_el = await card.query_selector(".base-search-card__title")
                comp_el = await card.query_selector(".base-search-card__subtitle")
                link_el = await card.query_selector("a.base-card__full-link")
                loc_el = await card.query_selector(".job-search-card__location")

                title = (await title_el.inner_text()).strip() if title_el else ""
                company = (await comp_el.inner_text()).strip() if comp_el else ""
                raw_link = await link_el.get_attribute("href") if link_el else ""
                link = raw_link.split("?")[0] if raw_link else ""
                location = (await loc_el.inner_text()).strip() if loc_el else "Paris, France"

                if not title or not link or not is_relevant_job(title):
                    continue

                slug = link.rstrip("/").split("/")[-1]
                results.append({
                    "id": f"linkedin:{slug}",
                    "platform": "LinkedIn",
                    "title": title,
                    "company": company,
                    "city": location,
                    "contract": "Stage (Internship)",
                    "url": link
                })
        except Exception as e:
            print(f"[Error LinkedIn] on '{kw}': {e}", file=sys.stderr)

    await page.close()
    unique = {j["id"]: j for j in results}
    print(f"[Discovery] LinkedIn found {len(unique)} opportunities.")
    return list(unique.values())


# -------------------------------------------------------------
# 3. Indeed France (Playwright)
# -------------------------------------------------------------
async def scrape_indeed(browser: Browser) -> List[Dict[str, Any]]:
    print("[Discovery] Scanning Indeed France...")
    page = await browser.new_page(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    results = []
    keywords = ["stage ia", "stage llm", "stage machine learning", "stage ai engineer"]

    for kw in keywords:
        encoded_kw = urllib.parse.quote(kw)
        url = f"https://fr.indeed.com/jobs?q={encoded_kw}&l=Paris&fromage=14"
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            await page.wait_for_timeout(2500)
            cards = await page.query_selector_all(".job_seen_beacon")
            for card in cards:
                title_el = await card.query_selector("h2.jobTitle span, a[data-jk] span")
                comp_el = await card.query_selector("[data-testid=\"company-name\"]")
                loc_el = await card.query_selector("[data-testid=\"text-location\"]")
                link_el = await card.query_selector("a[data-jk]")

                title = (await title_el.inner_text()).strip() if title_el else ""
                company = (await comp_el.inner_text()).strip() if comp_el else "Entreprise"
                loc = (await loc_el.inner_text()).strip() if loc_el else "Paris"
                jk = await link_el.get_attribute("data-jk") if link_el else ""

                if not title or not jk or not is_relevant_job(title):
                    continue

                results.append({
                    "id": f"indeed:{jk}",
                    "platform": "Indeed",
                    "title": title,
                    "company": company,
                    "city": loc,
                    "contract": "Stage (Internship)",
                    "url": f"https://fr.indeed.com/viewjob?jk={jk}"
                })
        except Exception as e:
            print(f"[Error Indeed] on '{kw}': {e}", file=sys.stderr)

    await page.close()
    unique = {j["id"]: j for j in results}
    print(f"[Discovery] Indeed found {len(unique)} opportunities.")
    return list(unique.values())


# -------------------------------------------------------------
# 4. HelloWork France (Playwright)
# -------------------------------------------------------------
async def scrape_hellowork(browser: Browser) -> List[Dict[str, Any]]:
    print("[Discovery] Scanning HelloWork France...")
    page = await browser.new_page(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    results = []
    keywords = ["stage+ia", "stage+machine+learning", "stage+intelligence+artificielle"]

    for kw in keywords:
        url = f"https://www.hellowork.com/fr-fr/emploi/recherche.html?k={kw}&l=Paris&c=Stage"
        try:
            await page.goto(url, wait_until="networkidle", timeout=25000)
            await page.wait_for_timeout(1500)
            links = await page.query_selector_all("a[href*=\"/fr-fr/emplois/\"]")
            for l in links:
                href = await l.get_attribute("href")
                raw_text = (await l.inner_text()).strip()
                if not href or not raw_text or "\n" not in raw_text:
                    continue

                lines = [p.strip() for p in raw_text.split("\n") if p.strip()]
                title = lines[0]
                company = lines[1] if len(lines) > 1 else "Entreprise"
                loc = lines[2] if len(lines) > 2 else "Paris"

                if not is_relevant_job(title):
                    continue

                full_url = href if href.startswith("http") else f"https://www.hellowork.com{href}"
                slug = href.split("/")[-1].replace(".html", "")

                results.append({
                    "id": f"hellowork:{slug}",
                    "platform": "HelloWork",
                    "title": title,
                    "company": company,
                    "city": loc,
                    "contract": "Stage (Internship)",
                    "url": full_url
                })
        except Exception as e:
            print(f"[Error HelloWork] on '{kw}': {e}", file=sys.stderr)

    await page.close()
    unique = {j["id"]: j for j in results}
    print(f"[Discovery] HelloWork found {len(unique)} opportunities.")
    return list(unique.values())


# -------------------------------------------------------------
# Master Multi-Platform Discovery Orchestrator
# -------------------------------------------------------------
async def scrape_all_portals() -> List[Dict[str, Any]]:
    """
    Executes scans concurrently across WTTJ, LinkedIn, Indeed, and HelloWork.
    """
    all_jobs = []

    # 1. WTTJ (HTTP API - Fast)
    wttj_task = scrape_wttj()

    # 2. Browser-based scrapers (Playwright)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        
        # Run scraping in browser
        linkedin_jobs = await scrape_linkedin(browser)
        indeed_jobs = await scrape_indeed(browser)
        hellowork_jobs = await scrape_hellowork(browser)
        
        await browser.close()

    wttj_jobs = await wttj_task

    all_jobs.extend(wttj_jobs)
    all_jobs.extend(linkedin_jobs)
    all_jobs.extend(indeed_jobs)
    all_jobs.extend(hellowork_jobs)

    # Global deduplication by ID
    deduped = {j["id"]: j for j in all_jobs}
    print(f"\n=======================================================")
    print(f"🎯 Total Multi-Platform Scanned: {len(deduped)} jobs")
    print(f" - WTTJ: {len(wttj_jobs)}")
    print(f" - LinkedIn: {len(linkedin_jobs)}")
    print(f" - Indeed: {len(indeed_jobs)}")
    print(f" - HelloWork: {len(hellowork_jobs)}")
    print(f"=======================================================\n")
    return list(deduped.values())
