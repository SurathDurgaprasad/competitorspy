# competitorspy

A small Python tool that checks a list of competitors' public web pages once a week and tells
you what changed: price moves (old → new), products or plans added and removed, headline and
call-to-action rewording, new job postings, new blog posts. Each change gets a significance
score. The weekly report comes out as HTML, Markdown and JSON.

It is built to be a polite crawler. It follows robots.txt, identifies itself, rate-limits
itself, uses conditional GETs, and never logs in or tries to get past a paywall or a bot check.

It runs for one person from a single config, or as a hosted weekly service for many clients
(`run-all`, email through Resend, optional Postgres): see [Hosted service](#hosted-service) and
[DEPLOY.md](DEPLOY.md).

All companies in this repository (Bramblecloud, Quillstack, Ferntide Labs) are made up. The
fixtures and the example config point only at local servers on `127.0.0.1`.

A sample report (HTML, Markdown and JSON) generated from the fixtures is in
`examples/sample-report/`.

## Setup (Python 3.11+)

Windows 11 (PowerShell):

```powershell
cd competitorspy
py -3.14 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test]"     # PyYAML, beautifulsoup4, Jinja2, pytest
.\.venv\Scripts\python -m pip install -e ".[llm]"      # optional: anthropic SDK for --llm summaries
.\.venv\Scripts\python -m pip install -e ".[hosted]"   # optional: psycopg, only for CS_DATABASE_URL
```

Linux / macOS:

```bash
cd competitorspy
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pip install -e ".[llm]"        # optional
.venv/bin/python -m pip install -e ".[hosted]"     # optional
```

Dependencies are installed into `.venv` only. HTTP and email use the standard library
(`urllib`). Without installing, `PYTHONPATH=src python3 -m competitorspy ...` also works when
PyYAML, beautifulsoup4 and Jinja2 are present. Below, `competitorspy` means
`.\.venv\Scripts\competitorspy` on Windows and `.venv/bin/competitorspy` on Linux/macOS.

## Usage

```bash
# Fetch every configured page for a week, store snapshots, write the report
competitorspy run --config my-config.yaml --week 2026-W52

# Rebuild the report from stored snapshots (default: latest stored week)
competitorspy report --config my-config.yaml --week 2026-W52 --format html

# The hosted weekly job: every client config in a folder
competitorspy run-all --configs-dir clients-live --out output --send
```

| Option | Meaning |
|---|---|
| `--week 2026-W52` | ISO week. `run` defaults to the current week, `report` to the latest stored week. |
| `--format all\|html\|md\|json` | Which report files to write (default `all`). |
| `--out DIR` | Output directory (default `<report_dir>/<week>/`). |
| `--llm` | Use Claude for the per-competitor summary if `ANTHROPIC_API_KEY` is set. |
| `--no-report` (`run` only) | Fetch and store only. |
| `--send` | Email the report to the config's `client.email` (see [Hosted service](#hosted-service)). A baseline week is never mailed. |
| `--configs-dir DIR` (`run-all` only) | Folder of client configs (`*.yaml`, `*.yml`). |

`run-all` writes `<out>/<client id>/<week>/report.*` (default `--out output`) and
`<out>/run-summary-<week>.json`. One broken config does not stop the others.

Exit codes: `0` success, `1` nothing to report (no snapshots for that week) or, for `run-all`,
at least one client failed, `2` bad config, week or folder.

The diff baseline is the latest earlier week that has a snapshot, so the first week you run is a
baseline and reports no changes. Running the same week again replaces that week's snapshots.

### Offline demo

```bash
python scripts/demo.py            # Windows: .\.venv\Scripts\python scripts\demo.py
python demo/build_demo.py         # then rebuild the landing page from the new sample report
```

This serves the three fixture sites on `127.0.0.1:8101-8103`, runs `2026-W51` against the week 1
pages and `2026-W52` against the week 2 pages, writes `examples/sample-report/`, prints the
server logs, then stops the servers.

## Configuration

```yaml
settings:
  user_agent: competitorspy/1.0   # must start with "competitorspy/" and contain no e-mail/personal info
  rate_limit_seconds: 1.0         # minimum gap between requests to one host; robots Crawl-delay wins if larger
  timeout_seconds: 10
  max_bytes: 2000000              # larger responses are rejected
  db_path: data/competitorspy.db  # relative to the config file
  report_dir: reports
  ignore_patterns: []             # extra regexes removed from page text before diffing

competitors:
  - name: Bramblecloud
    base_url: https://bramblecloud.example.com
    ignore_patterns: ['[\d,]+ visitors online now']
    pages:
      - {path: /pricing, type: pricing, selector: main, item_selector: .plan}
      - {url: https://bramblecloud.example.com/careers, type: careers}
```

* `type` is one of `homepage`, `pricing`, `product`, `careers`, `blog`, `other`. It sets how
  added/removed items are classified and which default item selector is used (`.plan`,
  `.product`, `.job`, `article`, `section`, ...).
* `selector` / `selectors`: optional CSS selectors that limit tracking to part of the page.
* `item_selector`: CSS selector for repeated items (plans, products, jobs, posts).
* `exclude_selectors`: CSS selectors to drop (promo banners, widgets).
* When `base_url` is set, every page must be on that site (`www.` ignored).
* `client:` (optional for a personal run, required by `run-all`): `id` (defaults to the file
  name), `name`, `email` (report recipient for `--send`) and `plan` (`starter`, `growth` or
  `agency`; the plan's competitor and page limits are checked when the file loads). See
  `examples/client.yaml`.
* Built-in ignore patterns remove timestamps that include a time of day, CSRF/XSRF tokens,
  session IDs, request IDs and nonces. Scripts, styles, nav, footer, hidden elements and form
  fields are always stripped.

See `examples/config.yaml` for a complete example.

## Environment variables

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | Optional. Only read when `--llm` is passed. Without it, summaries are deterministic. |
| `COMPETITORSPY_LLM_MODEL` | Optional model override for `--llm` (default `claude-opus-5-5`). |
| `CS_DATABASE_URL` | Optional. A `postgres://` / `postgresql://` URL (e.g. Supabase) used instead of each config's SQLite `db_path`. Needs the `hosted` extra. |
| `CS_SEND_ENABLED` | `1` turns on `--send`. Anything else keeps mail off. |
| `CS_RESEND_API_KEY`, `CS_MAIL_FROM` | Resend API key and sender, both needed to send. |
| `CS_SEND_ONLY_TO` | Optional comma-separated allow-list of recipients, for first live runs. |

Secrets are read from the environment only. `.env.example` lists the names. Copy it to `.env`
(which `.gitignore` excludes) or set the variables in your shell. Nothing is hardcoded.

## Ethics and legal notes

* **robots.txt is always respected.** It is fetched first for every host and checked again
  before every redirect hop. A disallowed page is never requested and shows up in the report as
  `skipped: disallowed by robots.txt`. If robots.txt returns a 4xx, everything is allowed (RFC
  9309). If it returns a 5xx or can't be reached, nothing on that host is crawled.
* **It identifies itself honestly** as `competitorspy/1.0`. The config rejects user agents that
  pretend to be a browser or contain an e-mail address.
* **It is gentle.** Requests to each host are spaced out, robots `Crawl-delay` is honoured, and
  timeouts and size caps are enforced. Conditional GET (`If-None-Match` / `If-Modified-Since`)
  means unchanged pages cost a `304`.
* **No logins, no paywall bypass.** No cookies or credentials are sent. A 401/402/403/407 is
  reported as an error and never retried. A page that shows a bot check (CAPTCHA widget,
  "verify you are human") or a password form is skipped and listed with the reason. The tool
  runs no JavaScript and does no CAPTCHA solving or proxy rotation.
* Only monitor public pages you are entitled to read. Check each site's terms of service. Some
  forbid automated access even where robots.txt allows it. You are responsible for following
  the laws that apply to you (copyright and database rights, computer-misuse law, competition
  law). Store as little as you need: snapshots hold page text and the raw HTML, nothing more.
* With `--llm`, only the extracted change list (titles, old/new values, URLs) is sent to the
  Anthropic API, never whole pages. The prompt tells the model to treat that text as data, not
  instructions.

## Architecture

```
config.yaml ──► config.py ──► runner.py ──► fetcher.py (robots, rate limit, conditional GET)
                                 │                │
                                 │          extract.py (strip boilerplate, ignore patterns,
                                 │                      headlines / CTAs / items / prices)
                                 ▼
                             storage.py (SQLite or Postgres: one snapshot per client+competitor+url+week)
                                 │
              report.py ◄── diff.py (classify + score changes vs previous week)
                 │    └──── summarize.py (Deterministic | Anthropic, behind one interface)
                 ▼
       report.json / report.md / report.html (Jinja2 template, no JavaScript)
                 │
             mailer.py (Resend, only with --send and CS_SEND_ENABLED=1)
```

| Module | Responsibility |
|---|---|
| `config.py` | Loads and validates YAML, resolves paths, validates ISO weeks, client section and `PLANS` limits. |
| `fetcher.py` | `PoliteFetcher`: robots.txt via `urllib.robotparser`, per-host `RateLimiter`, manual robots-checked redirects, timeouts, size cap, 304 handling, no credentials, bot-check and sign-in pages skipped. |
| `extract.py` | `extract_page()` → `PageContent` (title, headlines, CTAs, items with prices, text lines). `find_prices()` detects `$`, `€`, `£`, `¥`, `₹` and ISO currency codes. |
| `storage.py` | `snapshots` table: client, status, validators (ETag/Last-Modified), extracted content JSON, zlib-compressed raw HTML. `Store` (SQLite) and `PostgresStore` run the same queries; `open_store()` picks one. |
| `runner.py` | One weekly pass. On a 304 it re-extracts the stored HTML so config changes still apply. |
| `diff.py` | `diff_pages()` → `Change` list: `pricing_change`, `new_product`/`removed_product`, `new_job`/`removed_job`, `new_blog_post`, `new_section`/`removed_section`, `headline_change`, `cta_change`, `item_changed`, `text_change`. |
| `summarize.py` | `Summarizer` protocol, `DeterministicSummarizer` (default), `AnthropicSummarizer` (falls back to deterministic on any error or refusal). |
| `report.py` | Builds the report dict and renders JSON, Markdown and HTML. |
| `mailer.py` | `Mailer`: Resend HTTP API, off unless `CS_SEND_ENABLED=1`, optional recipient allow-list. |
| `cli.py` | `competitorspy run` / `report` / `run-all`. |

**Significance score.** Each change gets a base score: price changes 50 plus the size of the move
in percent (capped at 90), removed product 50, new product 45 (55 on a pricing page), headline
35, CTA 30, new section 25, new job 25, new blog post 15, minor text 5 to 20. A competitor's
score is its largest change plus a quarter of the rest, capped at 100. Levels: high ≥ 60,
medium ≥ 30, low > 0.

## Hosted service

| Path | What it does |
|---|---|
| `competitorspy run-all` | The weekly job: every client config in a folder, reports per client, optional email |
| `Dockerfile` | Installs the package and runs `run-all` once on `/app/clients`; non-root user |
| `.github/workflows/weekly.yml` | Mondays 07:00 IST: tests, then `run-all --send` on `clients-live/` (needs `CS_DATABASE_URL`) |
| `clients-live/` | Real client configs go here (empty now) |
| `examples/client.yaml` | Template client config |
| `demo/` | Landing page (`index.html`, built by `demo/build_demo.py` from the sample report and `PLANS`) |
| `DEPLOY.md` | Hosting choices, accounts to open in order, secrets, go-live steps |

### Plans (in `config.PLANS`, also drive the landing page)

| Plan | ₹/month | Competitors | Pages each |
|---|---|---|---|
| Starter | 999 | 3 | 5 |
| Growth | 2,499 | 8 | 10 |
| Agency | 4,999 | 25 | 15 |

No sign-up, billing or client dashboard yet: clients are added as config files.

Tests: see [TESTING.md](TESTING.md).
