# Ashby Mass Job Applicator

An automated job application agent that discovers "Forward Deployed Engineer" positions on Ashby and uses AI to fill out and submit applications with tailored responses.

## Overview

This tool automates the job application process in three phases:

1. **Discovery**: Uses SerpAPI to search Google for jobs on `jobs.ashbyhq.com`
2. **Analysis**: Fetches and analyzes job posting pages to extract metadata
3. **Application**: Uses a browser-use agent (powered by GPT-4) to complete and submit applications

The agent automatically:
- Fills in personal information (name, email, phone, LinkedIn, GitHub)
- Uploads your resume
- Generates tailored answers to open-ended questions based on the specific role and company
- Handles dropdowns and selection fields intelligently
- Detects and reports CAPTCHA challenges

## Prerequisites

- **Python 3.11+** (uses modern type hints)
- **OpenAI API key** (for GPT models)
- **SerpAPI key** (for job search)
- **Resume PDF** ready to upload
- **Chrome/Chromium** installed (for browser automation)

## Installation

1. **Clone and navigate to the directory**
   ```bash
   cd ashbyAgent
   ```

2. **Create a virtual environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure your environment**
   ```bash
   cp .env.example .env
   ```

## Configuration

Edit `.env` with your information:

### Required Settings

```bash
# API Keys
OPENAI_API_KEY=sk-...                          # Your OpenAI API key
SERPAPI_KEY=...                                # Your SerpAPI key

# Applicant Information
APPLICANT_NAME=Your Full Name
APPLICANT_EMAIL=your.email@example.com
APPLICANT_PHONE=+1234567890
APPLICANT_LINKEDIN=https://linkedin.com/in/yourprofile
APPLICANT_GITHUB=https://github.com/yourusername
APPLICANT_LOCATION=San Francisco, CA
APPLICANT_START_DATE=June 2026
RESUME_PATH=/path/to/your/resume.pdf
```

### Applicant Background

Customize this to tailor the AI's responses to open-ended questions:

```bash
APPLICANT_BACKGROUND=Software engineer with experience in full-stack development and distributed systems. Built production systems handling real-world scale. Strong communicator with client-facing experience.
```

### Optional Settings

```bash
# Model Selection (gpt-5.5, gpt-5.4-mini, gpt-5.4-nano)
OPENAI_MODEL=gpt-5.4-mini

# Search Configuration
SEARCH_QUERY=site:jobs.ashbyhq.com ("forward deployed engineer" OR "forward deployed")
MAX_RESULTS=100

# Agent Behavior
MAX_AGENT_STEPS=25        # Max steps per application
DELAY_BETWEEN_APPS=5      # Seconds to wait between applications
HEADLESS=false            # Set to true to hide browser window
```

## Usage

Run the application agent:

```bash
python ashby_apply.py
```

### What Happens

1. **Job Discovery**: Searches Google via SerpAPI for matching jobs
2. **Page Analysis**: Fetches each job page to extract company and role details
3. **Application Loop**: For each job:
   - Opens the job posting in a browser
   - Reads the job description
   - Fills out the application form
   - Generates tailored answers to free-text questions
   - Uploads your resume
   - Submits the application
   - Logs the result (success, CAPTCHA blocked, or error)

### Live Monitoring

- Watch the browser automation in real-time (if `HEADLESS=false`)
- Monitor console logs for progress and status updates
- Check `results/` directory for output files

## Output

Results are saved in the `results/` directory:

- **`run_YYYYMMDD_HHMMSS.log`**: Detailed execution log for each run
- **`results_YYYYMMDD.json`**: JSON array of application outcomes

### Result Statuses

- `applied`: Successfully submitted application
- `skipped_captcha`: CAPTCHA challenge detected, application skipped
- `uncertain`: Application completed but outcome unclear
- `error`: Technical error occurred

### Example Results JSON

```json
[
  {
    "status": "applied",
    "url": "https://jobs.ashbyhq.com/company/job-uuid",
    "detail": "SUCCESS: Application submitted successfully"
  },
  {
    "status": "skipped_captcha",
    "url": "https://jobs.ashbyhq.com/other-company/job-uuid",
    "detail": "CAPTCHA_BLOCKED"
  }
]
```

## How It Works

### Browser Automation

The tool uses the `browser-use` library, which:
- Controls a real Chrome/Chromium browser
- Uses GPT-4 to interpret web pages and make decisions
- Handles dynamic content and JavaScript-heavy applications
- Can adapt to different form layouts

### Tailored Responses

For open-ended questions like "Why are you interested?" or "Tell us about a project":
- The agent reads the job description
- Uses your `APPLICANT_BACKGROUND` as context
- Generates 2-4 sentence tailored responses
- References the specific company and role

### CAPTCHA Handling

Ashby uses reCAPTCHA v3 (invisible, score-based):
- Most applications will succeed without challenge
- If a visible CAPTCHA appears, the agent reports `CAPTCHA_BLOCKED`
- You can manually complete blocked applications later

## Important Considerations

### Cost

- **OpenAI API**: Each application costs ~$0.10-0.30 depending on model and form complexity
- **SerpAPI**: Costs per search (100 searches ≈ $5-10)
- Use `gpt-5.4-nano` for lowest cost or `gpt-5.5` for best performance

### Rate Limiting

- Built-in delays between applications (`DELAY_BETWEEN_APPS`)
- SerpAPI has rate limits (handled with 1-second delays)
- Respect job boards' terms of service

### Accuracy

- The agent is highly effective but not perfect
- Review results to identify any failed applications
- Consider manually reviewing before mass submission
- Tailor `APPLICANT_BACKGROUND` for best results

### Ethics & Legal

- **Use responsibly**: Only apply to jobs you're genuinely qualified for and interested in
- **Personal information**: Ensure your data in `.env` is accurate
- **Terms of service**: Verify automation is permitted by the platforms you're using
- **Privacy**: Never commit `.env` to version control (already in `.gitignore`)

## Troubleshooting

### "Missing env vars" Error
- Ensure `.env` exists and contains `OPENAI_API_KEY` and `SERPAPI_KEY`

### "Resume not found" Error
- Verify `RESUME_PATH` points to an existing PDF file
- Use absolute paths (e.g., `/Users/you/Documents/resume.pdf`)

### Browser doesn't open
- Install Chrome or Chromium
- Check `browser-use` can find your browser binary

### All applications show "skipped_captcha"
- Try setting `HEADLESS=false` to see what's happening
- Some companies have stricter CAPTCHA requirements
- Consider manual review of these applications

### Agent takes wrong actions
- Increase `MAX_AGENT_STEPS` if forms are complex
- Review logs to see what the agent is attempting
- Adjust the task prompt in `build_task_prompt()` if needed

## Development

### Project Structure

```
ashbyAgent/
├── ashby_apply.py      # Main application script
├── config.py           # Configuration loader
├── requirements.txt    # Python dependencies
├── .env                # Your credentials (git-ignored)
├── .env.example        # Template for configuration
├── results/            # Output logs and JSON results
└── README.md           # This file
```

### Customization

- **Search query**: Modify `SEARCH_QUERY` in `.env` to target different roles
- **Task prompt**: Edit `build_task_prompt()` in `ashby_apply.py` to change agent behavior
- **Models**: Switch between GPT models for cost/quality tradeoffs

## License

This is a personal automation tool. Use at your own risk and responsibility.

---

**Questions or issues?** Check the logs in `results/` or review the source code comments for detailed information about each phase.
