# CompetitorSpy weekly job. Runs once and exits; a scheduler starts it each week.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements-hosted.txt .
RUN pip install --no-cache-dir -r requirements-hosted.txt

COPY competitorspy/ competitorspy/
COPY clients/ clients/
COPY fixtures/ fixtures/

RUN useradd --create-home --uid 10001 spy && mkdir -p /app/output && chown spy /app/output
USER spy

# Default: a safe fixture run. The scheduler overrides this with --live --send.
ENTRYPOINT ["python", "-m", "competitorspy"]
CMD ["run-all", "--clients-dir", "clients", "--fixtures-week", "week2", "--as-of", "2026-12-26T07:00"]
