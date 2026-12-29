# competitorspy go-live guide

Adapted from the cloud build's plan (Dec 27, 2026) to this code base. Nothing here has been
created yet. Every account is opened by Surath, and every secret is typed by Surath into the
hosting dashboard, never sent in chat.

## What runs

One command, once a week:

```bash
competitorspy run-all --configs-dir clients-live --out output --send
```

It reads every client config (`clients-live/*.yaml`, shaped like `examples/client.yaml`),
fetches each page politely, stores the snapshots, writes
`output/<client id>/<week>/report.{html,md,json}` plus `output/run-summary-<week>.json`, and
emails each report to the client's `email`. A client's first week is a baseline and is never
mailed. One broken config does not stop the others; the command then exits 1.

## Recommended setup

| Part | Service | What it does here |
|---|---|---|
| Source and weekly job | GitHub, private repository + GitHub Actions | `.github/workflows/weekly.yml` runs the tests, then `run-all --send` every Monday 07:00 IST. Reports are kept as run artifacts for 30 days |
| Snapshot database | Supabase Postgres | Table `competitorspy_snapshots`, created by the job on first run. Set `CS_DATABASE_URL` |
| Report email | Resend | `src/competitorspy/mailer.py` calls its HTTP API. Needs a verified sending domain |
| Landing page | Cloudflare Pages | Static upload of the `demo/` folder (`python3 demo/build_demo.py` first) |
| Payments (later) | Razorpay subscriptions | Not built; first clients can pay by invoice |

Each Actions run starts with an empty disk, so the job **needs** `CS_DATABASE_URL`: without a
lasting database every week would be a baseline. The workflow stops with an error if client
configs exist and the secret is missing.

### Trade-offs to know

- **Supabase free projects pause after about a week without activity** (from the PelliVerse
  plan, read Dec 26). A weekly job sits right at that edge. Choices: Supabase Pro once clients
  pay, or option B below. Check Supabase's docs on paused projects before relying on them.
- **GitHub's scheduled runs can start late**, sometimes by several minutes or more. Fine for a
  Monday report.
- **One runner IP for all reads.** Some sites block cloud IP ranges. The fetcher reports that as
  an error or a skipped page; it never tries to get round it.
- **The Postgres backend has not run against a real Postgres server yet.** Its queries are the
  SQLite ones with `%s` placeholders and are exercised in the tests through a stand-in
  connection. Do one run against the Supabase database (step 3 below) before the first client.

### Option B: one small server

Run the Docker image on any small Linux VM with a weekly cron line and SQLite on a disk volume.
The configs' `db_path` (for example `data/clients.db`) is relative to the config folder, so the
database lives on the clients volume:

```bash
docker build -t competitorspy .
sudo chown -R 10001 /srv/cs/clients /srv/cs/output      # the image runs as uid 10001
# crontab: Mondays 07:00 IST
0 7 * * 1  docker run --rm --env-file /srv/cs/.env -v /srv/cs/clients:/app/clients -v /srv/cs/output:/app/output competitorspy run-all --configs-dir /app/clients --out /app/output --send
```

No pause risk and one bill, but you look after the server (updates, backups of `/srv/cs/clients/data`).
Leave `CS_DATABASE_URL` out of `/srv/cs/.env` to use SQLite.

## Accounts to open, in this order

1. **Domain** for the service and its email (check the name and do a trademark search first). A
   softer name than "Spy" may sell better to Indian SMBs; worth deciding before buying the domain.
2. **GitHub**: this private repository already exists.
3. **Supabase**: one project (a second free project in the PelliVerse account works). Copy the
   Session pooler connection string.
4. **Resend**: add the domain and the DNS records it shows (SPF, DKIM), wait until it reads
   Verified, and create one API key with sending access only.
5. **Cloudflare**: Pages project for the landing page, on the same domain.
6. **Razorpay**: only once sign-up is built. KYC needs a live site with terms, privacy and refund pages.

## Secrets and settings (GitHub: Settings, Secrets and variables, Actions)

| Name | Kind | Value |
|---|---|---|
| `CS_DATABASE_URL` | Secret | Supabase connection string |
| `CS_RESEND_API_KEY` | Secret | Resend API key |
| `CS_MAIL_FROM` | Variable | `CompetitorSpy <reports@your-domain>` |
| `CS_SEND_ENABLED` | Variable | `0` at first, `1` when ready |
| `CS_SEND_ONLY_TO` | Variable | Your own address for the first runs, then empty |

`.env.example` lists the same names for a local run.

## Deploy steps once the accounts exist (each waits for your yes)

1. Add the secrets and variables above, with sending off.
2. Put one test client in `clients-live/` that watches your own site, and push.
3. Run the workflow by hand ("Run workflow", send unticked). Check the run's reports artifact and
   that the `competitorspy_snapshots` table appeared in Supabase. Run it again the next week (or
   by hand with a later week) and check the report compares the two.
4. Turn sending on with `CS_SEND_ONLY_TO` set to your address, run again, and read the email on your phone.
5. For each real client: check each competitor site's terms of use and robots.txt, then add the
   client's YAML file to `clients-live/` (plan limits are checked when it loads). The first week
   is a baseline; reports start the week after.
6. Clear `CS_SEND_ONLY_TO`. From then on the Monday schedule sends every report.
7. Build and upload `demo/` to Cloudflare Pages, after adding terms, privacy and contact pages.

## Before charging the first client

- Terms of service and a privacy policy. Clients give you their email and their competitors'
  names; India's DPDP Act applies to the email addresses.
- Decide whether the crawler's user agent should carry a bot-info page
  (`competitorspy/1.0 (+https://your-domain/bot)`). The config check accepts that form; it
  rejects e-mail addresses and browser-like agents.
- An unsubscribe line in the report footer.
- Decide how the first clients pay (invoice at first, Razorpay later).

## What was checked here (Dec 29, 2026, Linux, Python 3.13)

- The full test suite passes, including `run-all` over a folder of client configs with a fake
  mail API, and the hosting-file checks in `tests/test_hosting.py` (the workflow and Docker
  commands parse with the real CLI).
- Not run here: `docker build`, the GitHub workflow, a real Resend send, a real Postgres server.
  The Resend request shape comes from the cloud build; check it against Resend's docs on the
  first test send.
