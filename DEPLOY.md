# CompetitorSpy go-live guide (prepared Dec 27, 2026)

Nothing here has been created yet. Every account is opened by Surath, and every secret is typed by Surath into the hosting dashboard, never sent in chat.

## Recommended setup

| Part | Service | What it does here |
|---|---|---|
| Source and weekly job | GitHub, private repository + GitHub Actions | `.github/workflows/weekly.yml` runs the tests, then `run-all --live --send` every Monday 07:00 IST. Reports are also kept as run artifacts for 30 days |
| Snapshot database | Supabase Postgres | Table `cs_snapshots`, created by the job on first run. Set `CS_DATABASE_URL` |
| Report email | Resend | `competitorspy/mailer.py` calls its HTTP API. Needs a verified sending domain |
| Landing page | Cloudflare Pages | Static upload of the `demo/` folder |
| Payments (later) | Razorpay subscriptions | Not built yet; first clients can pay by invoice |

Why this setup: it reuses the GitHub, Cloudflare and Supabase accounts already planned for PelliVerse, runs with your laptop off, and needs no server to look after.

### Trade-offs to know

- **Supabase free projects pause after about a week without activity** (from the PelliVerse plan, read Dec 26). A weekly job sits right at that edge, so a run could find the database paused. Choices: upgrade to Supabase Pro once clients pay, or use option B below. A paused project keeps its data as far as I know, but check Supabase's docs before relying on that.
- **GitHub's scheduled runs can start late**, sometimes by several minutes or more at busy times. Fine for a Monday report, not for minute-level alerts.
- **One runner IP for all reads.** Some sites block cloud IP ranges. The fetcher reports that as a skipped page; it never tries to get round it.

### Option B: one small server

Run the Docker image on any small Linux VM with a weekly cron line and SQLite on a disk volume:

```bash
docker build -t competitorspy .
# crontab: Mondays 07:00 IST
0 7 * * 1  docker run --rm --env-file /srv/cs/.env -v /srv/cs/data:/app/output -v /srv/cs/clients:/app/clients-live competitorspy run-all --clients-dir clients-live --live --send --db /app/output/snapshots.sqlite
```

No pause risk and one bill, but you look after the server (updates, backups of `/srv/cs/data`).

## Accounts to open, in this order

1. **Domain** for the service and its email (check the name and do a trademark search first). A softer name than "Spy" may sell better to Indian SMBs; worth deciding before you buy the domain.
2. **GitHub**: one private repository, for example `competitorspy`. Connect it to Claude so I can push the code.
3. **Supabase**: one project (a second free project in the PelliVerse account works). Copy the Session pooler connection string.
4. **Resend**: add the domain and the DNS records it shows (SPF, DKIM), and wait until it reads Verified. Create one API key with sending access only.
5. **Cloudflare**: Pages project for the landing page, on the same domain.
6. **Razorpay**: only once sign-up is built. KYC needs a live site with terms, privacy and refund pages.

## Secrets and settings (entered by you in GitHub: Settings, Secrets and variables, Actions)

| Name | Kind | Value |
|---|---|---|
| `CS_DATABASE_URL` | Secret | Supabase connection string |
| `CS_RESEND_API_KEY` | Secret | Resend API key |
| `CS_MAIL_FROM` | Variable | `CompetitorSpy <reports@your-domain>` |
| `CS_SEND_ENABLED` | Variable | `0` at first, `1` when ready |
| `CS_SEND_ONLY_TO` | Variable | Your own address for the first runs, then empty |

## Deploy steps once the accounts exist (each waits for your yes)

1. Push this folder to the private repository.
2. Add the secrets and variables above, with sending off.
3. Run the workflow by hand ("Run workflow", send unticked) with `clients-live/` holding only a test client that watches your own site. Check the run's reports artifact.
4. Turn sending on with `CS_SEND_ONLY_TO` set to your address, run again, and read the email on your phone.
5. For each real client: check each competitor site's terms of use and robots.txt, then add the client's JSON file to `clients-live/`. The first week is a baseline; reports start the week after.
6. Clear `CS_SEND_ONLY_TO`. From then on the Monday schedule sends every report.
7. Upload `demo/` to Cloudflare Pages, after replacing the sample wording and adding terms, privacy and contact pages.

## Before charging the first client

- Terms of service and a privacy policy. Clients give you their email and their competitors' names; India's DPDP Act applies to the email addresses.
- A real bot page and contact address in `USER_AGENT` (`competitorspy/fetch.py`).
- An unsubscribe line in the report footer.
- Decide how the first clients pay (invoice at first, Razorpay later).

## What was checked here

- 73 tests pass, including the Postgres store against a local Postgres 16.
- The Docker image builds and runs the sample job, against SQLite and against Postgres.
- The GitHub workflow and the Resend call are written but have not run, since no accounts exist yet. The Resend request shape is from my knowledge of its API; check it against Resend's docs on the first test send.
