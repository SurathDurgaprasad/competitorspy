# CompetitorSpy

**See what your competitors changed on their websites this week, in one short report.**

CompetitorSpy is a small, free, open-source Python tool. Give it a list of competitors' public
pages and it reads them once a week, compares them with last week and tells you what changed:
price moves (old → new, with the change in percent), products or plans added and removed,
headline and call-to-action rewording, new sections, new job postings and new blog posts.
Each change gets a significance score. The report comes out as HTML, Markdown and JSON.

It is a polite crawler. It follows robots.txt, identifies itself, rate-limits itself, uses
conditional GETs, and never logs in or tries to get past a paywall or a bot check.

<!-- Add a screenshot here: docs/screenshot.png (the landing page's price board or a weekly report). -->

**Live demo:** coming soon (link placeholder). Until then, open `demo/index.html` in a browser
or see the sample report in `examples/sample-report/`.

All companies in this repository (Bramblecloud, Quillstack, Ferntide Labs) are made up. The
fixtures and the example config point only at local servers on `127.0.0.1`.

## Features

- **Prices and products:** reads prices in `$ € £ ¥ ₹` and ISO currency codes from the page
  itself, shows old and new side by side, and spots plans or products that appear or disappear.
- **Wording, jobs and news:** reworded headlines and calls to action, new or removed sections,
  job openings, blog posts.
- **No noise:** timestamps, CSRF tokens, session and request IDs, visitor counters, scripts,
  navigation and footers are ignored. Add your own ignore patterns per site.
- **Significance scores** per change and per competitor, biggest changes first.
- **Reports you own:** HTML (no JavaScript), Markdown and JSON files, snapshots in SQLite or
  your own Postgres. Optional email through Resend.
- **Claude summaries with your own key:** on the command line (`--llm` with your
  `ANTHROPIC_API_KEY`) or on the landing page (paste your key in the browser). Without a key,
  the built-in deterministic summaries are used.
- **Runs for free:** on your own computer, or as a weekly GitHub Actions job in your own fork.
- **Many watch lists:** `run-all` runs every watch list in a folder; one broken file does not
  stop the others.

## Bring your own Claude key (privacy)

CompetitorSpy has no server of its own and never holds anyone's key.

- **Landing page** (`demo/`): the "Your Claude API key" panel keeps the key in this browser
  only, in `sessionStorage` (forgotten when the tab closes) or, if you tick "Remember on this
  device", in `localStorage`. "Remove key" deletes it from both. The key is sent only with your
  own AI requests, straight from your browser to Anthropic through the official
  `@anthropic-ai/sdk` (loaded from esm.sh, `dangerouslyAllowBrowser: true`). It is never put in
  a URL, never logged, and never sent anywhere else. Without a key the page stays in template
  mode and shows the built-in summaries. You can also open a `report.json` from your own run;
  it is read in the browser and not uploaded.
- **Command line:** `--llm` reads `ANTHROPIC_API_KEY` from your environment. Error text written
  into a report is scrubbed of keys.
- Either way only the extracted change list (labels, titles, old/new values, scores, page
  links) goes to Claude, never whole pages, and the prompt tells the model to treat that text
  as data, not instructions.
- **Usage is billed to your own Anthropic account.** Get a key at
  https://platform.claude.com/settings/keys. The default model is `claude-opus-5-5` (the page
  also offers `claude-opus-5-6`, `claude-sonnet-5-6` and `claude-haiku-5-5`; the command line
  takes `COMPETITORSPY_LLM_MODEL`).

## Run it locally (Python 3.11+)

Linux / macOS:

```bash
git clone https://github.com/SurathDurgaprasad/competitorspy.git
cd competitorspy
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"       # PyYAML, beautifulsoup4, Jinja2, pytest
.venv/bin/python -m pip install -e ".[llm]"        # optional: anthropic SDK for --llm summaries
.venv/bin/python -m pip install -e ".[hosted]"     # optional: psycopg, only for CS_DATABASE_URL
.venv/bin/python scripts/demo.py                   # offline demo, writes examples/sample-report/
```

Windows 11 (PowerShell):

```powershell
git clone https://github.com/SurathDurgaprasad/competitorspy.git
cd competitorspy
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test]"
.\.venv\Scripts\python scripts\demo.py
```

Without installing, `PYTHONPATH=src python3 -m competitorspy ...` also works when PyYAML,
beautifulsoup4 and Jinja2 are present. Below, `competitorspy` means `.venv/bin/competitorspy`
(Windows: `.\.venv\Scripts\competitorspy`).

### Watch your own competitors

```bash
cp examples/watchlist.yaml watchlists/my-shop.yaml     # then edit the competitors and pages
competitorspy run --config watchlists/my-shop.yaml     # first run is the baseline
competitorspy run --config watchlists/my-shop.yaml     # next week: the report shows the changes
competitorspy report --config watchlists/my-shop.yaml --format html
competitorspy run-all --configs-dir watchlists --out output   # every watch list in the folder
```

| Option | Meaning |
|---|---|
| `--week 2026-W52` | ISO week. `run` defaults to the current week, `report` to the latest stored week. |
| `--format all\|html\|md\|json` | Which report files to write (default `all`). |
| `--out DIR` | Output directory (default `<report_dir>/<week>/`). |
| `--llm` | Use Claude for the per-competitor summary if `ANTHROPIC_API_KEY` is set. |
| `--no-report` (`run` only) | Fetch and store only. |
| `--send` | Email the report to the config's `client.email` (needs the mail settings below). A baseline week is never mailed. |
| `--configs-dir DIR` (`run-all` only) | Folder of watch lists (`*.yaml`, `*.yml`). |

`run-all` writes `<out>/<client id>/<week>/report.*` and `<out>/run-summary-<week>.json`.
Exit codes: `0` success, `1` nothing to report (no snapshots for that week) or, for `run-all`,
at least one watch list failed, `2` bad config, week or folder.

The diff baseline is the latest earlier week that has a snapshot, so the first week you run is a
baseline and reports no changes. Running the same week again replaces that week's snapshots.

### The landing page

```bash
.venv/bin/python demo/build_demo.py     # rebuilds demo/index.html from the sample report
python3 -m http.server -d demo 8000     # then open http://127.0.0.1:8000
```

`demo/` is a static site with relative paths: `index.html`, `report.html`, `config.js`
(repository link, default model, model list, SDK URL) and `byok.js` (the key panel and the
Claude brief). There is no backend, so there is no API address to configure.

## Run the tests

```bash
.venv/bin/python -m pytest -q                # or: PYTHONPATH=src python3 -m pytest -q
node --test tests/js/*.test.mjs              # landing page key handling, Node 18+, no packages
```

The tests make no real network calls. See [TESTING.md](TESTING.md).

## Deploy for free

- **Landing page on GitHub Pages:** `.github/workflows/pages.yml` publishes `demo/` on every
  push to `main` once the repository is public (Settings > Pages > Source: GitHub Actions).
- **Weekly reports in your own fork:** `.github/workflows/weekly.yml` is off by default. In your
  fork, add watch lists to `watchlists/` and set the repository variable
  `CS_WEEKLY_ENABLED=1`. GitHub Actions minutes are free for public repositories.
- **Or your own machine:** a weekly cron line, or the `Dockerfile` (runs `run-all` once).

No backend server is needed, so there is nothing to host on Hugging Face Spaces. Details,
optional free database and email: [DEPLOY.md](DEPLOY.md).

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
* `client:` (optional for a single run, required by `run-all`): who the report is for. `id`
  (defaults to the file name) keeps each watch list's snapshots apart in a shared database,
  `name`, and an optional `email` (report recipient for `--send`). See
  `examples/watchlist.yaml`.
* There is no limit on the number of competitors or pages.
* Built-in ignore patterns remove timestamps that include a time of day, CSRF/XSRF tokens,
  session IDs, request IDs and nonces. Scripts, styles, nav, footer, hidden elements and form
  fields are always stripped.

See `examples/config.yaml` for a complete example.

## Environment variables

All optional, read by the command line only (your computer or your own fork's Actions job).

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | Only read when `--llm` is passed. Without it, summaries are deterministic. |
| `COMPETITORSPY_LLM_MODEL` | Model override for `--llm` (default `claude-opus-5-5`). |
| `CS_DATABASE_URL` | A `postgres://` / `postgresql://` URL (for example a free Supabase project) used instead of each config's SQLite `db_path`. Needs the `hosted` extra. |
| `CS_SEND_ENABLED` | `1` turns on `--send`. Anything else keeps mail off. |
| `CS_RESEND_API_KEY`, `CS_MAIL_FROM` | Resend API key and sender, both needed to send. |
| `CS_SEND_ONLY_TO` | Comma-separated allow-list of recipients. |

`.env.example` lists the names. Copy it to `.env` (which `.gitignore` excludes) or set the
variables in your shell. Nothing is hardcoded.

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
             mailer.py (Resend, optional, only with --send and CS_SEND_ENABLED=1)
```

| Module | Responsibility |
|---|---|
| `config.py` | Loads and validates YAML, resolves paths, validates ISO weeks and the client section. |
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

## Project structure

| Path | What it is |
|---|---|
| `src/competitorspy/` | The package (modules above, `templates/report.html`) |
| `tests/` | pytest suite, fixture server, network guard; `tests/js/` Node tests for the landing page |
| `fixtures/sites/` | Three made-up companies, two weeks each |
| `examples/config.yaml` | Config for the offline demo (local fixture servers only) |
| `examples/watchlist.yaml` | Template watch list for your own competitors |
| `examples/sample-report/` | Report generated by `scripts/demo.py` |
| `watchlists/` | Your watch lists for `run-all` and the weekly job (empty here) |
| `scripts/demo.py` | Offline demo: serves the fixtures on `127.0.0.1:8101-8103`, runs two weeks |
| `demo/` | Static landing page (`template.html` → `index.html` via `build_demo.py`, `config.js`, `byok.js`) |
| `.github/workflows/` | `tests.yml` (CI), `pages.yml` (landing page), `weekly.yml` (opt-in weekly job) |
| `Dockerfile` | Runs `run-all` once over `/app/watchlists`; non-root user |
| `DEPLOY.md`, `TESTING.md` | Free hosting guide, test notes |

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT, see [LICENSE](LICENSE).
