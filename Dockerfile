# competitorspy weekly job. Runs once and exits; a scheduler (cron, a platform job) starts it each week.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir ".[hosted,llm]"

# /app/watchlists: watch lists (mount a volume; their db_path such as data/watchlists.db lives there too)
# /app/output:  reports and run-summary-<week>.json
RUN useradd --create-home --uid 1000 spy \
 && mkdir -p /app/watchlists /app/output && chown spy /app/watchlists /app/output
USER spy

# Default: run every config in /app/watchlists without sending (an empty folder just says so).
# The scheduler adds --send once the mail settings are in place.
ENTRYPOINT ["competitorspy"]
CMD ["run-all", "--configs-dir", "/app/watchlists", "--out", "/app/output"]
