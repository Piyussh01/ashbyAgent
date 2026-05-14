"""
Ashby Mass Job Applicator
─────────────────────────
Discovers "Forward Deployed Engineer" jobs on jobs.ashbyhq.com via SerpAPI,
then uses a browser-use Agent (GPT-4o) to fill and submit each application
with LLM-generated tailored answers.

Usage:
    1. cp .env.example .env   # fill in your keys & info
    2. pip install -r requirements.txt
    3. python ashby_apply.py
"""

import asyncio
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from browser_use import Agent, Browser
from browser_use import ChatOpenAI as BrowserUseOpenAI

import config

# ── Logging ───────────────────────────────────────────────
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

LOG_FILE = RESULTS_DIR / f"run_{datetime.now():%Y%m%d_%H%M%S}.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE)],
)
log = logging.getLogger("ashby")


# ═══════════════════════════════════════════════════════════
# Phase 1 – Job Discovery via SerpAPI
# ═══════════════════════════════════════════════════════════

def search_jobs(query: str, max_results: int) -> list[dict]:
    """Return a list of {url, title, snippet} from Google via SerpAPI."""
    if not config.SERPAPI_KEY:
        log.error("SERPAPI_KEY is empty. Set it in .env")
        sys.exit(1)

    jobs: list[dict] = []
    start = 0

    while len(jobs) < max_results:
        resp = requests.get(
            "https://serpapi.com/search",
            params={
                "q": query,
                "api_key": config.SERPAPI_KEY,
                "engine": "google",
                "num": 10,
                "start": start,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        organic = data.get("organic_results", [])
        if not organic:
            break

        for hit in organic:
            link = hit.get("link", "")
            # Keep only actual job-posting URLs (have a UUID-looking slug)
            if "jobs.ashbyhq.com" in link and re.search(
                r"/[0-9a-f]{8}-", link
            ):
                jobs.append(
                    {
                        "url": link,
                        "title": hit.get("title", ""),
                        "snippet": hit.get("snippet", ""),
                    }
                )

        start += 10
        total = data.get("search_information", {}).get("total_results", 0)
        if start >= total:
            break
        time.sleep(1)

    # Deduplicate by URL
    seen = set()
    unique: list[dict] = []
    for j in jobs:
        if j["url"] not in seen:
            seen.add(j["url"])
            unique.append(j)

    log.info(f"SerpAPI returned {len(unique)} unique job postings")
    return unique[:max_results]


# ═══════════════════════════════════════════════════════════
# Phase 2 – Page Analysis & CAPTCHA Pre-filter
# ═══════════════════════════════════════════════════════════

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    )
}


def analyze_page(url: str) -> dict | None:
    """Fetch an Ashby posting page and extract metadata.

    Returns None if the page can't be reached.
    NOTE: Ashby embeds reCAPTCHA v3 (invisible, score-based) on ALL pages.
    This does NOT present a visible challenge — it scores silently in a real
    browser.  We skip HTML-based CAPTCHA detection entirely and let the
    browser-use agent report if submission is actually blocked.
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as exc:
        log.warning(f"  Could not fetch {url}: {exc}")
        return None

    html = resp.text
    soup = BeautifulSoup(html, "html.parser")

    # ── Metadata ──────────────────────────────────────────
    h1 = soup.find("h1")
    title = h1.get_text(strip=True) if h1 else "Unknown Title"

    parsed = urlparse(url)
    segments = [s for s in parsed.path.split("/") if s]
    company = segments[0] if segments else "unknown"

    # Grab first 2 000 chars of visible text as a description digest
    desc_el = soup.find("div", class_=re.compile(r"posting|description|content", re.I))
    description = ""
    if desc_el:
        description = desc_el.get_text(separator="\n", strip=True)[:2000]

    return {
        "url": url,
        "title": title,
        "company": company,
        "description": description,
    }


# ═══════════════════════════════════════════════════════════
# Phase 3 – browser-use Agent Application
# ═══════════════════════════════════════════════════════════

def build_task_prompt(job: dict) -> str:
    """Build the natural-language task for the browser-use agent."""
    return f"""\
You are filling out a job application on an Ashby-hosted careers page.

STEP 1 — Navigate to the job posting:
  {job['url']}

STEP 2 — Read the page to understand the role and company.

STEP 3 — Scroll down to the application form and fill it in:

  Field mapping (use whichever fields appear on the form):
    Name / Full name        → {config.APPLICANT_NAME}
    Email                   → {config.APPLICANT_EMAIL}
    Phone                   → {config.APPLICANT_PHONE}
    LinkedIn                → {config.APPLICANT_LINKEDIN}
    GitHub                  → {config.APPLICANT_GITHUB}
    Website / Portfolio     → {config.APPLICANT_GITHUB}
    Location / City         → {config.APPLICANT_LOCATION}
    Start date / Earliest   → {config.APPLICANT_START_DATE}

STEP 4 — Upload resume:
  Click the resume/CV upload button and select:
  {config.RESUME_PATH}

STEP 5 — Open-ended / free-text questions:
  For ANY text-area or free-text question (e.g. "Why are you interested?",
  "Tell us about a project", "What motivates you?", "Cover letter", etc.),
  write a thoughtful 2-4 sentence answer **tailored to this specific company
  and role**. Reference the job description you read in Step 2.

  Use this candidate background for context:
  {config.APPLICANT_BACKGROUND}

  Company: {job['company']}
  Role: {job['title']}

STEP 6 — Dropdowns / selects:
  For location-preference selects, choose the option most consistent
  with being based in {config.APPLICANT_LOCATION}.
  For work-authorization / visa selects, choose the most appropriate option.
  For "How did you hear about us?" select "Other" or similar.

STEP 7 — CAPTCHA check:
  If you see a CAPTCHA challenge (checkbox, image grid, puzzle, etc.)
  that you cannot bypass, STOP and output exactly: CAPTCHA_BLOCKED

STEP 8 — Review and submit:
  Scroll through the filled form to verify, then click Submit / Apply.

STEP 9 — Report the result:
  After submission (or failure), output a one-line summary:
    SUCCESS: <confirmation message>   OR
    CAPTCHA_BLOCKED                    OR
    ERROR: <what went wrong>

RULES:
  • Do NOT click Sign In / Log In buttons.
  • Do NOT create any accounts.
  • If a field is not on the form, skip it.
  • If a required field has no obvious value, leave a reasonable default.
"""


async def apply_to_job(job: dict, llm, browser: Browser) -> dict:
    """Run a browser-use agent to complete one application."""
    fallback = BrowserUseOpenAI(model=config.OPENAI_FALLBACK_MODEL, api_key=config.OPENAI_API_KEY)
    agent = Agent(
        task=build_task_prompt(job),
        llm=llm,
        fallback_llm=fallback,
        browser=browser,
        max_actions_per_step=5,
        available_file_paths=[config.RESUME_PATH],
    )

    try:
        result = await agent.run(max_steps=config.MAX_AGENT_STEPS)
        text = str(result).upper()

        if "CAPTCHA_BLOCKED" in text:
            return {"status": "skipped_captcha", "url": job["url"], "detail": str(result)}
        if "SUCCESS" in text:
            return {"status": "applied", "url": job["url"], "detail": str(result)}
        # Ambiguous — still log it
        return {"status": "uncertain", "url": job["url"], "detail": str(result)}

    except Exception as exc:
        return {"status": "error", "url": job["url"], "detail": str(exc)}


# ═══════════════════════════════════════════════════════════
# Orchestrator
# ═══════════════════════════════════════════════════════════

async def run():
    # ── Pre-flight checks ─────────────────────────────────
    missing = []
    if not config.OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not config.SERPAPI_KEY:
        missing.append("SERPAPI_KEY")
    if missing:
        log.error(f"Missing env vars: {', '.join(missing)}. Fill in .env")
        sys.exit(1)
    if not Path(config.RESUME_PATH).exists():
        log.error(f"Resume not found: {config.RESUME_PATH}")
        sys.exit(1)

    # ── Phase 1: Discover ─────────────────────────────────
    log.info("Phase 1 ▸ Searching for jobs…")
    raw_jobs = search_jobs(config.SEARCH_QUERY, config.MAX_RESULTS)

    # ── Phase 2: Analyze ──────────────────────────────────
    log.info("Phase 2 ▸ Analyzing job pages…")
    jobs: list[dict] = []
    fetch_errors = 0

    for raw in raw_jobs:
        info = analyze_page(raw["url"])
        if info is None:
            fetch_errors += 1
            continue
        jobs.append(info)
        log.info(f"  ✓ Queued: {info['company']} — {info['title']}")

    log.info(f"Queued {len(jobs)} jobs  |  Failed to fetch {fetch_errors}")

    if not jobs:
        log.warning("No eligible jobs found. Try broadening the search query.")
        return

    # ── Phase 3: Apply ────────────────────────────────────
    log.info("Phase 3 ▸ Applying via browser-use agent…")
    llm = BrowserUseOpenAI(model=config.OPENAI_MODEL, api_key=config.OPENAI_API_KEY)
    browser = Browser(headless=config.HEADLESS)

    results: list[dict] = []
    results_file = RESULTS_DIR / f"results_{datetime.now():%Y%m%d}.json"

    try:
        for idx, job in enumerate(jobs, 1):
            log.info(f"[{idx}/{len(jobs)}] {job['company']} — {job['title']}")
            result = await apply_to_job(job, llm, browser)
            results.append(result)

            tag = {"applied": "OK", "skipped_captcha": "SKIP", "error": "FAIL"}.get(
                result["status"], "??"
            )
            log.info(f"  ➜ {tag}  ({result['status']})")

            # Persist incrementally
            results_file.write_text(json.dumps(results, indent=2))

            if idx < len(jobs):
                await asyncio.sleep(config.DELAY_BETWEEN_APPS)
    finally:
        await browser.close()

    # ── Summary ───────────────────────────────────────────
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    log.info("─" * 50)
    log.info("Run complete.")
    for status, n in sorted(counts.items()):
        log.info(f"  {status:20s}  {n}")
    log.info(f"Results saved to {results_file}")


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
