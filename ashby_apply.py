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
import sqlite3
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
# force=True: browser_use installs root handlers at import time, which makes
# a plain basicConfig() a silent no-op (this is why log files were empty).
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE)],
    force=True,
)
log = logging.getLogger("ashby")


# ── Local dedupe database ─────────────────────────────────
class JobStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                url TEXT PRIMARY KEY,
                role TEXT NOT NULL,
                title TEXT,
                company TEXT,
                status TEXT NOT NULL,
                detail TEXT,
                first_seen TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def has_seen(self, url: str) -> bool:
        row = self.conn.execute("SELECT status FROM jobs WHERE url = ?", (url,)).fetchone()
        if row is None:
            return False
        return row[0] not in {"queued", "in_progress"}

    def claim(self, job: dict) -> bool:
        now = datetime.now().isoformat(timespec="seconds")
        row = self.conn.execute("SELECT status FROM jobs WHERE url = ?", (job["url"],)).fetchone()
        if row is not None:
            if row[0] not in {"queued", "in_progress"}:
                return False
            self.conn.execute(
                """
                UPDATE jobs
                SET role = ?, title = ?, company = ?, status = ?, updated_at = ?
                WHERE url = ?
                """,
                (
                    job["role"],
                    job.get("title", ""),
                    job.get("company", ""),
                    "queued",
                    now,
                    job["url"],
                ),
            )
            self.conn.commit()
            return True

        try:
            self.conn.execute(
                """
                INSERT INTO jobs (url, role, title, company, status, detail, first_seen, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["url"],
                    job["role"],
                    job.get("title", ""),
                    job.get("company", ""),
                    "queued",
                    "",
                    now,
                    now,
                ),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def update_result(self, result: dict) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        self.conn.execute(
            """
            UPDATE jobs
            SET status = ?, detail = ?, updated_at = ?
            WHERE url = ?
            """,
            (result["status"], result.get("detail", ""), now, result["url"]),
        )
        self.conn.commit()

    def pending_jobs(self) -> list[dict]:
        """Jobs claimed in a previous run but never finished (e.g. the run
        crashed or every agent died) — requeue them without a new search."""
        rows = self.conn.execute(
            """
            SELECT url, role, title, company FROM jobs
            WHERE status IN ('queued', 'in_progress')
            """
        ).fetchall()
        return [
            {"url": r[0], "role": r[1], "title": r[2], "company": r[3]}
            for r in rows
        ]

    def mark_in_progress(self, job: dict) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        self.conn.execute(
            """
            UPDATE jobs
            SET status = ?, updated_at = ?
            WHERE url = ?
            """,
            ("in_progress", now, job["url"]),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


async def close_browser(browser: Browser) -> None:
    for method_name in ("close", "stop", "kill"):
        method = getattr(browser, method_name, None)
        if method is None:
            continue
        result = method()
        if asyncio.iscoroutine(result):
            await result
        return


def classify_agent_result(result) -> dict:
    # Classify on the agent's final answer (the done-action text), not the
    # AgentHistoryList repr — in the repr the summary is buried inside
    # {'text': "SUCCESS: ..."} and line-anchored regexes never match.
    final = None
    final_fn = getattr(result, "final_result", None)
    if callable(final_fn):
        try:
            final = final_fn()
        except Exception:
            final = None
    summary = str(final) if final else str(result)
    upper = summary.upper()

    if "CAPTCHA_BLOCKED" in upper:
        status = "skipped_captcha"
    elif "FLAGGED AS POSSIBLE SPAM" in upper:
        status = "flagged_spam"
    elif re.search(r"\bERROR\s*:", upper):
        status = "error"
    elif re.search(r"\bSUCCESS\s*:", upper):
        status = "applied"
    else:
        status = "uncertain"

    detail = summary if final else str(result)
    return {"status": status, "detail": detail}


# ═══════════════════════════════════════════════════════════
# Phase 1 – Job Discovery via SerpAPI
# ═══════════════════════════════════════════════════════════

def search_jobs(query: str, max_results: int, role: str) -> list[dict]:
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

    log.info(f"SerpAPI returned {len(unique)} unique job postings for {role}")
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


def analyze_page(url: str, role: str) -> dict | None:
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
        "role": role,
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
  Do NOT click "Autofill with resume", "Autofill application", "Parse resume",
  or any similar resume-autofill button. Only use the upload/file picker control.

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
  • Do NOT use resume autofill. Upload the file only.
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
        result = await asyncio.wait_for(
            agent.run(max_steps=config.MAX_AGENT_STEPS),
            timeout=config.JOB_TIMEOUT_SECONDS,
        )
        classified = classify_agent_result(result)
        return {"status": classified["status"], "url": job["url"], "detail": classified["detail"]}

    except asyncio.TimeoutError:
        return {
            "status": "timeout",
            "url": job["url"],
            "detail": f"Timed out after {config.JOB_TIMEOUT_SECONDS} seconds",
        }
    except Exception as exc:
        return {"status": "error", "url": job["url"], "detail": str(exc)}


def make_browser(worker_name: str) -> Browser:
    """One fresh Browser per job: browser_use tears the session down at the
    end of every Agent.run(), so a reused Browser fails all later jobs with
    'CDP client not initialized'."""
    profile_dir = config.PROFILES_DIR / worker_name.replace("#", "_")
    profile_dir.mkdir(parents=True, exist_ok=True)
    kwargs = {
        "headless": config.HEADLESS,
        "user_data_dir": str(profile_dir),
        "wait_between_actions": config.WAIT_BETWEEN_ACTIONS,
    }
    if config.CHROME_EXECUTABLE_PATH:
        kwargs["executable_path"] = config.CHROME_EXECUTABLE_PATH
    return Browser(**kwargs)


async def role_worker(
    role: str,
    worker_id: int,
    queue: asyncio.Queue,
    store: JobStore,
    results: list[dict],
    results_file: Path,
    result_lock: asyncio.Lock,
) -> None:
    llm = BrowserUseOpenAI(model=config.OPENAI_MODEL, api_key=config.OPENAI_API_KEY)
    worker_name = f"{role}#{worker_id}"

    while True:
        job = await queue.get()
        if job is None:
            queue.task_done()
            break

        store.mark_in_progress(job)
        log.info(f"[{worker_name}] Applying: {job['company']} — {job['title']}")
        browser = make_browser(worker_name)
        try:
            result = await apply_to_job(job, llm, browser)
        finally:
            await close_browser(browser)
        result["role"] = role
        result["title"] = job.get("title", "")
        result["company"] = job.get("company", "")
        store.update_result(result)

        tag = {
            "applied": "OK",
            "skipped_captcha": "SKIP",
            "flagged_spam": "SPAM",
            "timeout": "TIMEOUT",
            "error": "FAIL",
        }.get(result["status"], "??")
        log.info(f"[{worker_name}] {tag} ({result['status']}) {job['url']}")

        async with result_lock:
            results.append(result)
            results_file.write_text(json.dumps(results, indent=2))

        queue.task_done()
        await asyncio.sleep(config.DELAY_BETWEEN_APPS)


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

    store = JobStore(config.JOBS_DB_PATH)
    results: list[dict] = []
    results_file = RESULTS_DIR / f"results_{datetime.now():%Y%m%d}.json"
    result_lock = asyncio.Lock()
    queues: dict[str, asyncio.Queue] = {}
    worker_tasks: list[asyncio.Task] = []

    try:
        # ── Phase 1/2: Discover, analyze, and claim unseen jobs ─────────
        total_queued = 0
        total_seen = 0
        fetch_errors = 0
        queued_urls: set[str] = set()

        for plan in config.ROLE_PLANS:
            queues[plan["name"]] = asyncio.Queue()

        # Requeue jobs left over from a previous interrupted run
        for job in store.pending_jobs():
            if job["role"] in queues:
                await queues[job["role"]].put(job)
                queued_urls.add(job["url"])
                total_queued += 1
        if total_queued:
            log.info(f"Requeued {total_queued} pending jobs from previous runs")

        for plan in config.ROLE_PLANS:
            role = plan["name"]
            log.info(f"Searching for {role} jobs...")
            raw_jobs = search_jobs(plan["query"], config.MAX_RESULTS_PER_ROLE, role)

            for raw in raw_jobs:
                if raw["url"] in queued_urls or store.has_seen(raw["url"]):
                    total_seen += 1
                    continue

                info = analyze_page(raw["url"], role)
                if info is None:
                    fetch_errors += 1
                    continue

                if store.claim(info):
                    await queues[role].put(info)
                    queued_urls.add(info["url"])
                    total_queued += 1
                    log.info(f"  Queued [{role}]: {info['company']} — {info['title']}")
                else:
                    total_seen += 1

        log.info(
            f"Queued {total_queued} new jobs | Already seen {total_seen} | Fetch errors {fetch_errors}"
        )

        if total_queued == 0:
            log.warning("No new jobs found. Local database prevented duplicate applications.")
            return

        # ── Phase 3: Apply with role-specific concurrent workers ────────
        total_workers = sum(plan["workers"] for plan in config.ROLE_PLANS)
        log.info(f"Applying with {total_workers} browser workers...")

        for plan in config.ROLE_PLANS:
            role = plan["name"]
            for worker_id in range(1, plan["workers"] + 1):
                worker_tasks.append(
                    asyncio.create_task(
                        role_worker(
                            role,
                            worker_id,
                            queues[role],
                            store,
                            results,
                            results_file,
                            result_lock,
                        )
                    )
                )

        for plan in config.ROLE_PLANS:
            role = plan["name"]
            for _ in range(plan["workers"]):
                await queues[role].put(None)

        await asyncio.gather(*worker_tasks)
    finally:
        store.close()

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
