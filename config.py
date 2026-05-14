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

# ── Agent Behaviour ───────────────────────────────────────
MAX_AGENT_STEPS = int(os.getenv("MAX_AGENT_STEPS", "25"))
DELAY_BETWEEN_APPS = int(os.getenv("DELAY_BETWEEN_APPS", "5"))
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"
