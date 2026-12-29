# Testing competitorspy

## How to run

```powershell
cd competitorspy
.\.venv\Scripts\python -m pip install -e ".[test]"   # first time only
.\.venv\Scripts\python -m pytest -v
```

Linux / macOS:

```bash
cd competitorspy
.venv/bin/python -m pip install -e ".[test]"         # first time only
.venv/bin/python -m pytest -v
# or, without installing the package (PyYAML, beautifulsoup4, Jinja2, pytest present):
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider
# landing page scripts (Node 18+, no packages):
node --test tests/js/*.test.mjs
```

The tests make no real network calls. Every HTTP request goes to `tests/fixture_server.py`, a
`http.server` bound to `127.0.0.1` on a random port. An autouse guard (`tests/conftest.py`)
makes any socket connect to a non-loopback address raise, and `test_network_guard.py` proves
the guard works. `ANTHROPIC_API_KEY` is removed from the environment for every test, and the
LLM client is always a fake object. The optional settings (`CS_DATABASE_URL`, `CS_SEND_ENABLED`,
`CS_RESEND_API_KEY`, `CS_MAIL_FROM`, `CS_SEND_ONLY_TO`) are removed too, the mail API is a fake
HTTP callable, and Postgres is a stand-in connection. All servers are stopped in fixture teardown.

Request spacing is checked on a fake clock (`FakeClock` and `clocked_fetcher` in
`tests/conftest.py`): the rate limiter's `sleep` advances the clock instantly and the start of
every request is recorded, so the spacing assertions are exact and do not depend on how busy
the machine is. The tests also check that every request a fixture server saw went through the
limiter.

## Fixture sites

`fixtures/sites/<site>/week1|week2/` holds three invented companies:

| Site | What changes from week 1 to week 2 | robots.txt disallows | Cache headers |
|---|---|---|---|
| Bramblecloud (USD) | Starter $9 → $12, new Scale plan $79, new headline + CTA, new "Edge caching" section, new SRE job, new blog post | `/internal/`, `/admin/` | ETag + Last-Modified |
| Quillstack (EUR) | Pro €40 → €35, Quill Archive removed, Quill AI Assist added; careers page byte-identical | `/admin/`, `/pricing-beta.html` | ETag + Last-Modified |
| Ferntide Labs (GBP) | Only noise: timestamps, CSRF tokens, session/request IDs, visitor counter; blog byte-identical | `/careers/` | Last-Modified only |

Every page also carries a different CSRF token (hidden input and meta tag), a "Last updated"
timestamp and a request ID each week, so noise filtering is tested on all three sites.

## What is covered

| Area | Tests |
|---|---|
| Price detection (`$ € £`, ISO codes, thousands separators, plain numbers ignored) | `test_extract.py` |
| Boilerplate stripping (nav, footer, scripts, hidden inputs), whitespace normalisation, ignore patterns, CSS selectors, item/exclude selectors | `test_extract.py` |
| Change classification: price old → new with %, new/removed products, new/removed jobs, new blog posts, headline/CTA changes, new sections, text changes; score ordering | `test_diff.py` |
| Config validation: page types, URL schemes, `path` needs `base_url`, bad regexes, UA must be `competitorspy/…` with no e-mail, ISO weeks | `test_config.py` |
| Config: client section (id from file name, email), no limit on competitors or pages, an old `plan:` key is ignored, pages must be on the competitor's `base_url` site (`www.` ignored) | `test_config.py` |
| Fetcher: UA header, no cookies/auth, robots.txt fetched first and cached, disallowed path never requested (server log), 404 robots → allow, 503 robots → crawl nothing, per-host rate limit (fake clock, exact spacing), injected-clock limiter, `Crawl-delay` (fake clock), ETag 304, Last-Modified-only 304, changed page → 200, timeout, 401/402/403 not bypassed and not retried, redirect into a disallowed path never followed, allowed redirect followed, non-http scheme, size cap, bot-check and sign-in pages skipped and not retried, prose about CAPTCHA and "Log in" links still read | `test_fetcher.py` |
| Storage: round trip, same-week rerun replaces, previous-week baseline, validators for conditional GET, clients kept apart in one file, migration of a pre-client SQLite file, Postgres code path (Postgres SQL on a stand-in connection), `open_store()` backend choice | `test_storage.py` |
| Mailer: refuses unless every switch is on (enabled, key, sender, allow-list), Resend request shape, API error raises | `test_mailer.py` |
| `run-all`: two weeks over a folder with two watch lists sharing one database plus a broken config (exit 1, others still run, summary lists the failure), baseline not mailed, week 2 mailed only to the client with an email, reports per client, empty folder, missing `client:` section, bad week / folder, `--send` with mail switched off | `test_run_all.py` |
| Hosting files: example configs load; `weekly.yml` runs only with `CS_WEEKLY_ENABLED=1` and its command parses with the CLI; `tests.yml` runs on push and pull requests; `pages.yml` publishes `demo/` with the Pages actions only when the repository is public; the Dockerfile command parses; the landing page builds from the sample report and matches the committed `demo/index.html`; every local file the page links exists; no prices or checkout words on the page; the key input is a password field with no value and "Remember" unticked | `test_hosting.py` |
| Landing page key handling (`demo/byok.js` on a small fake DOM): template mode without a key; Save keeps the key in `sessionStorage`, or `localStorage` when "Remember on this device" is ticked, and clears the field; Remove deletes it from both; empty or malformed keys refused at the field; no key means no SDK call; with a key the SDK gets the visitor's key with `dangerouslyAllowBrowser`, only the change list, the repo's model, and the text is shown; API errors fall back to the template summary without showing the key; a 401 stops and says so; nothing is logged | `tests/js/byok.test.mjs` |
| Summaries: deterministic text, stability, Anthropic path with a mocked client (model `claude-opus-5-5`, prompt contents), refusal and exception fall back to deterministic, no call when there are no changes, env-driven selection and model override, error text in the report never carries an API key | `test_summarize.py` |
| End to end via the CLI (`run` week 1 → `run` week 2 → `report`): every expected change is detected; Ferntide reports 0 changes; the 3 disallowed paths never appear in server logs and are listed as `skipped: disallowed by robots.txt`; 404 listed under errors; 304s for unchanged pages (ETag on Quillstack, If-Modified-Since on Ferntide); per-host request spacing ≥ the configured interval (fake clock); JSON/MD/HTML all written; HTML escapes page text and has no `<script>`; `report` regenerates and defaults to the latest week; first week is a baseline; exit codes 1 and 2 | `test_end_to_end.py` |

## Earlier run (2026-12-27, laptop build before the hosted pieces)

Command: `.\.venv\Scripts\python -m pytest -v`
Environment: Windows 11, Python 3.14.4, pytest 9.2.0

```
collected 94 items
tests/test_config.py ..........          10 passed
tests/test_diff.py ..............        14 passed
tests/test_end_to_end.py ..................  18 passed
tests/test_extract.py ................   16 passed
tests/test_fetcher.py ....................  20 passed
tests/test_network_guard.py .             1 passed
tests/test_storage.py .....               5 passed
tests/test_summarize.py ..........       10 passed
============================= 94 passed in 20.03s =============================
```

**94 passed, 0 failed, 0 skipped, 0 errors.**

## Run on 2026-12-29, before the open-source conversion

Command: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider`
Environment: Linux, Python 3.13, pytest (packages preinstalled; nothing installed for the run)

```
tests/test_config.py        19 passed
tests/test_diff.py          14 passed
tests/test_end_to_end.py    18 passed
tests/test_extract.py       16 passed
tests/test_fetcher.py       25 passed
tests/test_hosting.py        4 passed
tests/test_mailer.py         7 passed
tests/test_network_guard.py  1 passed
tests/test_run_all.py        6 passed
tests/test_storage.py        9 passed
tests/test_summarize.py     10 passed
129 passed
```

**129 passed, 0 failed, 0 skipped.** `scripts/demo.py` was rerun too: same 10 changes, 3
skipped, 1 error; only timestamps differed from the committed sample report.

Not run here: `docker build`, the GitHub workflow, a real Resend send and a real Postgres
server (see DEPLOY.md). The landing page was not opened in a browser (no browser available);
its build is tested.

## Latest run (2026-12-29, open-source conversion)

Commands: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider` and
`node --test tests/js/*.test.mjs`
Environment: Linux, Python 3.13, Node 22 (packages preinstalled; nothing installed for the run)

```
tests/test_config.py        17 passed
tests/test_diff.py          14 passed
tests/test_end_to_end.py    18 passed
tests/test_extract.py       16 passed
tests/test_fetcher.py       25 passed
tests/test_hosting.py        8 passed
tests/test_mailer.py         7 passed
tests/test_network_guard.py  1 passed
tests/test_run_all.py        6 passed
tests/test_storage.py        9 passed
tests/test_summarize.py     11 passed
132 passed
tests/js/byok.test.mjs       8 passed
```

`node --check` passed for `demo/config.js`, `demo/byok.js` and the page's inline script. The
landing page was not opened in a real browser here, and the live Anthropic call from the page
was not made (no key used).

## TDD notes

Tests were written before each module and seen failing first: missing-module failures for
`extract`/`diff`, `config`/`fetcher` and `storage`/`summarize`/`report`/`cli`, then real
assertion failures (for example, the 401/402/403 message wording). The regression test
`test_skipped_and_error_pages_not_listed_as_unchanged` was confirmed red by temporarily
reverting the fix, then green after restoring it.

## Manual checks done (2026-12-27)

* Ran `scripts/demo.py`: fixture servers on `127.0.0.1:8101-8103`, two weekly runs, sample report
  written to `examples/sample-report/`. The printed server logs show `/internal/roadmap.html`,
  `/pricing-beta.html` and `/careers/` were never requested. All servers stopped on exit.
* Opened the HTML report in headless Microsoft Edge at 1280 px and reviewed the screenshot:
  struck-through old price next to the new price, significance rule and meter per competitor,
  skipped/error table at the end.
* `competitorspy --help`; `report --llm` with no `ANTHROPIC_API_KEY` prints a note and falls back
  to deterministic summaries (exit 0); an invalid week `2026-W99` exits 2 with a clear error.
* Searched `src/`, `tests/`, `scripts/` and `examples/` for hardcoded keys: none.

## Known gaps

* **The live Claude API path is not exercised.** `AnthropicSummarizer` was tested only with a
  mocked client. The real call (official `anthropic` SDK 2.25, `beta.messages.create` with
  server-side fallbacks) has not run against the API because no key was used.
* **No JavaScript rendering.** Pages that build their content client-side will extract little
  or nothing. This is a deliberate choice: no headless browser.
* **Mobile layout was not screenshot-verified.** The headless Edge mobile capture hung and was
  stopped. The responsive CSS was reviewed by reading only.
* Item matching is by name. A product that is renamed shows up as removed plus added, not as a
  rename.
* Price detection covers `$ € £ ¥ ₹` and common ISO codes. Formats like `US$`, `kr`, or prices
  split across elements (`<sup>$</sup>9`) may be missed or merged.
* Robots `Crawl-delay` is parsed for the matching agent group; non-standard robots extensions
  (`Request-rate`, `Visit-time`) are ignored.
* The competitor score saturates at 100 when there are many changes (Bramblecloud in the sample).
  It ranks well, but it doesn't separate very busy weeks from each other.
* From the cloud build (`origin/main` history), these engine features were not carried over:
  offer/promotion lines, services, announcements, redesign detection (layout signature),
  schema.org JSON-LD products with a struck-through "was" price, product renames, the
  "what it may mean / you could" lines per change, and the plain-text and `.eml` report files
  (`--send` mails the HTML report with the Markdown as its text part instead).
* Fetching is sequential. That is fine for tens of pages; it is slow for hundreds.

## Verification rerun (2026-12-27) and the fix (2026-12-29)

`test_rate_limit_respected_per_host` failed once during an independent rerun: a gap between
server-side arrival times measured 0.179 s against the old 0.18 s bound (90% of 0.2 s). The
limiter spaces request *starts* on the client correctly, but arrival times at the fixture
server jitter with connection setup on a loaded machine. The 2026-12-27 workaround allowed a
50 ms tolerance. On 2026-12-29 the three wall-clock spacing tests (this one,
`test_rate_limit_spaces_requests_per_host` and `test_crawl_delay_from_robots_is_honoured`)
were moved to a fake clock instead, so they check exact spacing with no tolerance and no real
sleeping.

## Run on Linux with packages installed (2026-12-29)

Node 24.24, Python 3.13, on a cloud machine with each project's listed packages installed.

`PYTHONPATH=src python3 -m pytest -q`: 129 passed.
