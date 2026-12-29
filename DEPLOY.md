# Hosting CompetitorSpy for free

CompetitorSpy needs no server of its own. There are two parts, and both can run at no cost:

| Part | Where | Cost |
|---|---|---|
| Landing page (`demo/`) | GitHub Pages, published by `.github/workflows/pages.yml` | Free for public repositories |
| Weekly reports | Your own computer, or GitHub Actions in your own fork (`.github/workflows/weekly.yml`) | Free (Actions minutes are free for public repositories) |
| Snapshot database (optional) | SQLite file (default), or a free Postgres such as Supabase's free tier | Free |
| Report email (optional) | Resend's free tier | Free |
| Claude summaries (optional) | Your own Anthropic API key | Billed to your own Anthropic account |

Nothing here needs a payment card. There is no backend web service, so nothing goes on
Hugging Face Spaces, Cloudflare, Render or Cloud Run.

## 1. Landing page on GitHub Pages

1. Make the repository public (Pages from Actions needs a public repository on a free account).
2. Settings > Pages > Build and deployment > Source: **GitHub Actions**.
3. Push to `main` (or run "Landing page on GitHub Pages" by hand). The workflow rebuilds
   `demo/index.html` from the sample report with `python demo/build_demo.py` (standard library
   only) and publishes the `demo/` folder.

The page uses relative paths, so it works at `https://<user>.github.io/competitorspy/`. While the
repository is private the deploy job is skipped instead of failing.

`demo/config.js` holds the repository link, the default model, the model list and the SDK URL.
Visitors bring their own Claude key; the page calls Anthropic straight from their browser.

## 2. Weekly reports

### On your own computer

```bash
competitorspy run --config watchlists/my-shop.yaml --llm      # --llm only with ANTHROPIC_API_KEY set
```

A weekly cron line (Linux / macOS):

```bash
# Mondays 07:00 local time
0 7 * * 1  cd /path/to/competitorspy && .venv/bin/competitorspy run-all --configs-dir watchlists --out output
```

On Windows use Task Scheduler with `.venv\Scripts\competitorspy.exe run-all --configs-dir watchlists --out output`.

### In GitHub Actions, in your own fork

The upstream repository never reads real websites: `weekly.yml` runs only where the repository
variable `CS_WEEKLY_ENABLED` is `1`.

1. Fork the repository.
2. Add one or more watch lists to `watchlists/` (copy `examples/watchlist.yaml`). Check each
   competitor site's terms of use and robots.txt first, and keep `rate_limit_seconds: 10` or more.
3. Settings > Secrets and variables > Actions:

   | Name | Kind | Value |
   |---|---|---|
   | `CS_WEEKLY_ENABLED` | Variable | `1` to switch the job on |
   | `CS_DATABASE_URL` | Secret | Recommended: a Postgres URL, for example a free Supabase project (Session pooler string) |
   | `ANTHROPIC_API_KEY` | Secret | Optional: your own key, for Claude-written summaries |
   | `CS_RESEND_API_KEY` | Secret | Optional: Resend API key with sending access only |
   | `CS_MAIL_FROM` | Variable | Optional: `CompetitorSpy <reports@your-domain>` (a domain verified in Resend) |
   | `CS_SEND_ENABLED` | Variable | Optional: `1` to email reports |
   | `CS_SEND_ONLY_TO` | Variable | Optional: limit email to these addresses |

4. Run "Weekly competitor reports" by hand once (send unticked) and read the reports artifact.
   From then on it runs every Monday at 01:30 UTC.

Each Actions run starts with an empty disk, so without `CS_DATABASE_URL` every week is a
baseline and reports no changes (the job warns about it). With a database, the Postgres table
`competitorspy_snapshots` is created on the first run.

Things to know:

- **Supabase free projects pause after a period without activity.** A weekly job sits near
  that edge; check Supabase's current docs on paused projects. A local SQLite run has no such limit.
- **GitHub's scheduled runs can start late**, sometimes by several minutes or more.
- **One runner IP for all reads.** Some sites block cloud IP ranges. The fetcher reports that as
  an error or a skipped page; it never tries to get round it.
- **The Postgres backend has only run against a stand-in connection in the tests**, not a real
  Postgres server. Do one manual run and check the table before relying on it.

### With Docker

```bash
docker build -t competitorspy .
# the image runs as uid 1000; mount your watch lists and an output folder
docker run --rm --env-file .env -v "$PWD/watchlists:/app/watchlists" -v "$PWD/output:/app/output" competitorspy
```

The default command is `run-all --configs-dir /app/watchlists --out /app/output` without
sending. A watch list's `db_path` (for example `data/watchlists.db`) is relative to the
watch-list folder, so the SQLite file lives on that volume.

## What was checked (Dec 29, 2026, Linux, Python 3.13, Node 22)

- The pytest suite and the Node tests for the landing page pass; `tests/test_hosting.py`
  checks that the workflow and Docker commands parse with the real CLI, that `weekly.yml` is
  opt-in, that `pages.yml` publishes `demo/` only when public, and that the committed page is
  the built one.
- Not run here: `docker build`, the GitHub workflows themselves, a real Resend send, a real
  Postgres server, and the landing page against the live Anthropic API.
