import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ── API Keys ──────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
OPENAI_FALLBACK_MODEL = os.getenv("OPENAI_FALLBACK_MODEL", "gpt-5.4-nano")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")

# ── Applicant Details ─────────────────────────────────────
APPLICANT_NAME = os.getenv("APPLICANT_NAME", "Your Name")
APPLICANT_EMAIL = os.getenv("APPLICANT_EMAIL", "your.email@example.com")
APPLICANT_PHONE = os.getenv("APPLICANT_PHONE", "+1234567890")
APPLICANT_LINKEDIN = os.getenv("APPLICANT_LINKEDIN", "https://linkedin.com/in/yourprofile")
APPLICANT_GITHUB = os.getenv("APPLICANT_GITHUB", "https://github.com/yourusername")
APPLICANT_LOCATION = os.getenv("APPLICANT_LOCATION", "San Francisco, CA")
APPLICANT_START_DATE = os.getenv("APPLICANT_START_DATE", "June 2026")
RESUME_PATH = os.getenv(
    "RESUME_PATH",
    str(Path.home() / "Documents/Resume/April2026/Singhal_Resume.pdf"),
)
APPLICANT_BACKGROUND = os.getenv(
    "APPLICANT_BACKGROUND",
    (
        "Software engineer with experience in full-stack development "
        "and distributed systems. Built production systems handling "
        "real-world scale. Strong communicator with client-facing experience."
    ),
)

# ── Search ────────────────────────────────────────────────
SEARCH_QUERY = os.getenv(
    "SEARCH_QUERY",
    'site:jobs.ashbyhq.com ("forward deployed engineer" OR "forward deployed")',
)
MAX_RESULTS = int(os.getenv("MAX_RESULTS", "100"))
MAX_RESULTS_PER_ROLE = int(os.getenv("MAX_RESULTS_PER_ROLE", os.getenv("MAX_RESULTS", "100")))

ROLE_PLANS = [
    {
        "name": "forward_deployed",
        "query": os.getenv(
            "FORWARD_DEPLOYED_QUERY",
            'site:jobs.ashbyhq.com ("forward deployed engineer" OR "forward deployed")',
        ),
        "workers": int(os.getenv("FORWARD_DEPLOYED_WORKERS", "2")),
    },
    {
        "name": "full_stack",
        "query": os.getenv(
            "FULL_STACK_QUERY",
            'site:jobs.ashbyhq.com ("full stack engineer" OR "full-stack engineer")',
        ),
        "workers": int(os.getenv("FULL_STACK_WORKERS", "1")),
    },
    {
        "name": "ai_engineer",
        "query": os.getenv(
            "AI_ENGINEER_QUERY",
            'site:jobs.ashbyhq.com ("ai engineer" OR "machine learning engineer")',
        ),
        "workers": int(os.getenv("AI_ENGINEER_WORKERS", "1")),
    },
    {
        "name": "backend_engineer",
        "query": os.getenv(
            "BACKEND_ENGINEER_QUERY",
            'site:jobs.ashbyhq.com ("backend engineer" OR "back end engineer")',
        ),
        "workers": int(os.getenv("BACKEND_ENGINEER_WORKERS", "1")),
    },
]

# ── Agent Behaviour ───────────────────────────────────────
MAX_AGENT_STEPS = int(os.getenv("MAX_AGENT_STEPS", "40"))
DELAY_BETWEEN_APPS = int(os.getenv("DELAY_BETWEEN_APPS", "20"))
JOB_TIMEOUT_SECONDS = int(os.getenv("JOB_TIMEOUT_SECONDS", "420"))
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"
# Seconds the browser agent pauses between UI actions. Human-ish pacing
# improves Ashby's invisible reCAPTCHA v3 score and reduces spam flags.
WAIT_BETWEEN_ACTIONS = float(os.getenv("WAIT_BETWEEN_ACTIONS", "1.0"))

# Use the real Chrome binary when available — scores far better with
# reCAPTCHA v3 than the bundled Chromium.
_DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME_EXECUTABLE_PATH = os.getenv(
    "CHROME_EXECUTABLE_PATH",
    _DEFAULT_CHROME if Path(_DEFAULT_CHROME).exists() else "",
)

# ── Local State ───────────────────────────────────────────
STATE_DIR = Path(os.getenv("STATE_DIR", Path(__file__).parent / "state"))
JOBS_DB_PATH = Path(os.getenv("JOBS_DB_PATH", STATE_DIR / "jobs.sqlite3"))
# Persistent per-worker Chrome profiles (cookies/history accumulate, which
# also helps reCAPTCHA trust). Each worker gets its own subdirectory.
PROFILES_DIR = Path(os.getenv("PROFILES_DIR", STATE_DIR / "profiles"))
