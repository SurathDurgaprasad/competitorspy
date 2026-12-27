# CompetitorSpy (MVP)

CompetitorSpy reads the public web pages a client registers for each competitor, once a week, and sends one report: price cuts and rises, new and removed products, offers starting and ending, new services, job openings, announcements, redesigns and reworded copy. Every change links to the page it was seen on.

Status: working MVP, tested on two **made-up competitor sites** (`fixtures/`, reserved `.example` hosts) in two versions. Live reading is built and polite, but has not been pointed at any real business.

## Quick start

Python 3.11 or newer. No third-party packages.

```bash
cd businesses/competitorspy
python3 -m unittest discover -s tests -t .          # 73 tests (Postgres ones run when CS_TEST_DATABASE_URL is set)
python3 fixtures/make_fixtures.py                   # rebuild the two fake sites (week1, week2)
python3 -m competitorspy run --config clients/kaveri-home.json --fixtures-week week1 --as-of 2026-12-19T07:00
python3 -m competitorspy run --config clients/kaveri-home.json --fixtures-week week2 --as-of 2026-12-26T07:00
python3 demo/build_demo.py                          # rebuild the demo page from that run
```

The first run saves a baseline. The second writes `output/report-kaveri-home-2026-12-26.{html,txt,json,eml}`. The `.eml` is ready for any mail provider; nothing is sent.

Live mode (only after the checks under "Going live"): `--live` instead of `--fixtures-week`.

## Layout

| Path | What it does |
|---|---|
| `competitorspy/fetch.py` | `PoliteFetcher`: only registered competitor hosts; reads robots.txt first (own agent name, then `*`) and honours Disallow and Crawl-delay; at least 10 s between requests to a host (robots.txt counts); stops on CAPTCHA, bot checks and sign-in forms; reports HTTP errors without retry loops. `FixtureTransport` serves the fake sites |
| `competitorspy/extract.py` | Standard-library HTML parser → `PageData`: products and prices (schema.org JSON-LD first, then product/plan cards; struck-out price kept as "was"), jobs, services, announcements, offer lines, headings, menu, visible text by line (nav/header/footer left out), layout signature that changes on a redesign but not on a copy edit or an extra product card |
| `competitorspy/diff.py` | Compares two `PageData` and classifies 14 change kinds with severity (price moves of 10%+ are high, 2–10% medium) |
| `competitorspy/monitor.py` | One weekly run over a client config; merges the same change seen on several pages into one item with all links; lists skipped pages with the reason |
| `competitorspy/insights.py` | Fixed "what it may mean" and "you could" lines per change kind, so the report never claims more than the pages show |
| `competitorspy/report.py` | Email-safe HTML (tables, inline styles, no scripts), plain text, JSON, `.eml` |
| `competitorspy/store.py` | SQLite snapshots per client, page and run time, with an HTML hash |
| `competitorspy/config.py` | Client config loader (pages must be on the competitor's own domain) and plan limits |
| `clients/kaveri-home.json` | Sample client with two competitors and 10 pages |
| `fixtures/` | The two fake sites. UrbanBrew's robots.txt disallows one page and another page shows a bot check, so the report shows both being skipped |
| `demo/` | Demo page template, builder, built `index.html` and `report.html` |

## Plans (in `config.py`, also drive the demo page)

| Plan | ₹/month | Competitors | Pages each |
|---|---|---|---|
| Starter | 999 | 3 | 5 |
| Growth | 2,499 | 8 | 10 |
| Agency | 4,999 | 25 | 15 |

## Limits of this MVP

- Pages that build their content with JavaScript after load show up empty or partial. A headless browser worker (Playwright) is the next step for those, behind the same robots.txt and rate rules.
- Card detection relies on class names like `product`, `plan`, `job`, `service`, `post`, plus JSON-LD. Real sites will need per-site selectors now and then; the config has room for that.
- "Same-day alert on big price cuts" (Growth plan) is not built yet; the weekly run is.
- No sign-up, billing, client dashboard or scheduler yet.

## Going live

See [DEPLOY.md](DEPLOY.md): recommended hosting, accounts to open in order, secrets, and the deploy steps. Hosting pieces in this folder:

| Path | What it does |
|---|---|
| `competitorspy/store.py` | `open_store()`: SQLite file, or Postgres (Supabase) when given a `postgresql://` URL or `CS_DATABASE_URL` |
| `competitorspy/mailer.py` | Sends each report through Resend. Off unless `CS_SEND_ENABLED=1`; `CS_SEND_ONLY_TO` limits recipients for test runs |
| `python3 -m competitorspy run-all` | The weekly job: every client file in a folder, one bad client does not stop the rest, writes `run-summary-<date>.json` |
| `Dockerfile` | Runs the job once and exits; non-root user |
| `.github/workflows/weekly.yml` | Mondays 07:00 IST: tests, then `run-all --live --send` on `clients-live/` |
| `clients-live/` | Real client files go here (empty now) |
| `.env.example` | The settings the job reads |
