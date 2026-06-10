# Repository Guidelines

## Project Structure & Module Organization

This repository contains a Python automation tool for discovering Ashby job postings and applying through `browser-use`.

- `ashby_apply.py`: main entry point for search, page analysis, browser automation, logging, and result persistence.
- `config.py`: environment-backed configuration and defaults.
- `requirements.txt`: Python runtime dependencies.
- `README.md`: user-facing setup and usage documentation.
- `results/`: generated run logs and JSON outcomes. Treat these as operational artifacts, not source.
- `.env.example`: template for local configuration. Never commit real `.env` values.

## Build, Test, and Development Commands

Use Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python ashby_apply.py
```

- `pip install -r requirements.txt` installs runtime dependencies.
- `python ashby_apply.py` runs the full discovery, analysis, and application workflow.
- Set `MAX_RESULTS` low in `.env` during development, for example `MAX_RESULTS=1`, to avoid large automated runs.

## Coding Style & Naming Conventions

Write idiomatic Python with 4-space indentation, clear function boundaries, and type hints for public helpers. Existing code uses `snake_case` for functions and variables, uppercase constants for configuration-derived values, and `Path` for filesystem paths. Keep logging concise and structured through the module-level `log` logger. Prefer small, testable functions over adding more logic to `run()`.

## Testing Guidelines

There is no formal test suite yet. When adding one, use `pytest` and place tests under `tests/` with names like `test_search_jobs.py` or `test_config.py`. Mock network calls to SerpAPI, Ashby pages, OpenAI, and browser automation; do not run live applications in automated tests. For manual checks, use a temporary `.env` with `MAX_RESULTS=1`, `HEADLESS=false`, and a known test resume path.

## Commit & Pull Request Guidelines

Current history uses short, lowercase commit subjects such as `added README.md` and `base commit`. Continue with concise imperative or descriptive subjects, for example `add config validation` or `mock serpapi tests`.

Pull requests should include a brief summary, configuration changes, testing performed, and any risk around automation behavior. Include screenshots or log excerpts only when they clarify browser automation changes. Do not include API keys, personal applicant data, resumes, or generated `results/` output unless explicitly needed and sanitized.

## Security & Configuration Tips

Keep secrets and applicant data in `.env`; `.env.example` should contain placeholders only. Validate `RESUME_PATH` before runs and avoid hardcoding personal paths in source. Be careful when changing submission prompts, rate limits, or CAPTCHA handling; these directly affect live job applications.
