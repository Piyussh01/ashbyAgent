import json
import sqlite3
from collections import Counter
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import config

ROOT = Path(__file__).parent
RESULTS_DIR = ROOT / "results"


HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ashby Agent Dashboard</title>
  <style>
    :root { color-scheme: light dark; font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
    body { margin: 0; background: #f7f7f4; color: #1d2527; }
    header { padding: 18px 22px; border-bottom: 1px solid #d7d8d2; background: #ffffff; position: sticky; top: 0; z-index: 2; }
    h1 { margin: 0; font-size: 20px; }
    main { padding: 18px 22px 28px; display: grid; gap: 18px; }
    .meta { color: #64706f; font-size: 13px; margin-top: 4px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
    .stat, section { background: #fff; border: 1px solid #d7d8d2; border-radius: 8px; }
    .stat { padding: 12px; }
    .label { color: #64706f; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }
    .value { font-size: 26px; font-weight: 700; margin-top: 3px; }
    section { overflow: hidden; }
    h2 { font-size: 15px; margin: 0; padding: 12px 14px; border-bottom: 1px solid #e2e2dd; background: #fbfbf9; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid #ecece7; text-align: left; vertical-align: top; }
    th { color: #596563; font-size: 12px; background: #fbfbf9; }
    a { color: #1f6f86; text-decoration: none; }
    .status { font-weight: 700; }
    .applied { color: #147342; }
    .error, .timeout { color: #a33a2a; }
    .queued { color: #755a00; }
    .uncertain, .skipped_captcha { color: #7653a6; }
    .flagged_spam { color: #b05a00; }
    pre { margin: 0; padding: 12px 14px; max-height: 360px; overflow: auto; white-space: pre-wrap; font: 12px/1.45 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: #101416; color: #dce5e4; }
    @media (prefers-color-scheme: dark) {
      body { background: #101416; color: #eef4f2; }
      header, .stat, section { background: #171d1f; border-color: #30383a; }
      h2, th { background: #1d2426; border-color: #30383a; }
      th, td { border-color: #2b3335; }
      .meta, .label, th { color: #a7b2b0; }
    }
  </style>
</head>
<body>
  <header>
    <h1>Ashby Agent Dashboard</h1>
    <div class="meta">Refreshes every 5 seconds. Last update: <span id="updated">loading</span></div>
  </header>
  <main>
    <div class="grid" id="stats"></div>
    <section>
      <h2>By Role and Status</h2>
      <table>
        <thead><tr><th>Role</th><th>Status</th><th>Count</th></tr></thead>
        <tbody id="roleStatus"></tbody>
      </table>
    </section>
    <section>
      <h2>Recent Jobs</h2>
      <table>
        <thead><tr><th>Updated</th><th>Role</th><th>Status</th><th>Company</th><th>Title</th><th>URL</th></tr></thead>
        <tbody id="jobs"></tbody>
      </table>
    </section>
    <section>
      <h2>Latest Log</h2>
      <pre id="log">loading</pre>
    </section>
  </main>
  <script>
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    function stat(label, value) {
      return `<div class="stat"><div class="label">${esc(label)}</div><div class="value">${esc(value)}</div></div>`;
    }
    async function load() {
      const res = await fetch('/api/state');
      const data = await res.json();
      document.getElementById('updated').textContent = data.generated_at;
      document.getElementById('stats').innerHTML = [
        stat('Total', data.total),
        ...Object.entries(data.status_counts).map(([k, v]) => stat(k, v))
      ].join('');
      document.getElementById('roleStatus').innerHTML = data.role_status.map(r =>
        `<tr><td>${esc(r.role)}</td><td class="status ${esc(r.status)}">${esc(r.status)}</td><td>${esc(r.count)}</td></tr>`
      ).join('');
      document.getElementById('jobs').innerHTML = data.jobs.map(j =>
        `<tr><td>${esc(j.updated_at)}</td><td>${esc(j.role)}</td><td class="status ${esc(j.status)}">${esc(j.status)}</td><td>${esc(j.company)}</td><td>${esc(j.title)}</td><td><a href="${esc(j.url)}" target="_blank">open</a></td></tr>`
      ).join('');
      document.getElementById('log').textContent = data.log_tail || 'No log yet.';
    }
    load().catch(console.error);
    setInterval(() => load().catch(console.error), 5000);
  </script>
</body>
</html>
"""


def latest_log_tail() -> str:
    logs = sorted(RESULTS_DIR.glob("run_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not logs:
        return ""
    text = logs[0].read_text(errors="replace")
    return "\n".join(text.splitlines()[-80:])


def read_state() -> dict:
    db_path = Path(config.JOBS_DB_PATH)
    jobs = []
    status_counts = Counter()
    role_status = []
    if db_path.exists():
        conn = sqlite3.connect(db_path, timeout=2)
        conn.row_factory = sqlite3.Row
        try:
            status_counts = Counter(
                {
                    row["status"]: row["count"]
                    for row in conn.execute(
                        "SELECT status, COUNT(*) AS count FROM jobs GROUP BY status"
                    ).fetchall()
                }
            )
            role_status = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT role, status, COUNT(*) AS count
                    FROM jobs
                    GROUP BY role, status
                    ORDER BY role, status
                    """
                ).fetchall()
            ]
            rows = conn.execute(
                """
                SELECT url, role, title, company, status, updated_at
                FROM jobs
                ORDER BY updated_at DESC
                LIMIT 200
                """
            ).fetchall()
            jobs = [dict(row) for row in rows]
        finally:
            conn.close()

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": sum(status_counts.values()),
        "status_counts": dict(sorted(status_counts.items())),
        "role_status": role_status,
        "jobs": jobs,
        "log_tail": latest_log_tail(),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self.send_text(HTML, "text/html; charset=utf-8")
            return
        if path == "/api/state":
            self.send_text(json.dumps(read_state()), "application/json")
            return
        self.send_error(404)

    def send_text(self, text: str, content_type: str) -> None:
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Dashboard running at http://127.0.0.1:8765")
    server.serve_forever()


if __name__ == "__main__":
    main()
