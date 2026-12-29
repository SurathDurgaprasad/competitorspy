# Contributing to CompetitorSpy

Thanks for helping. Issues and pull requests are welcome.

## Before you start

- Open an issue first for anything larger than a small fix, so we can agree on the approach.
- Keep the crawler polite: robots.txt first, a named user agent, rate limits, no logins, no
  getting past bot checks or paywalls. Changes that weaken any of these will not be merged.
- Tests must never reach the network. Use the fixture sites in `fixtures/sites/` and the local
  server in `tests/fixture_server.py`; the autouse guard in `tests/conftest.py` blocks any other
  connection.
- Never commit API keys, `.env` files or real watch lists of someone else's competitors.

## Run the tests

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pytest -q
node --test tests/js/*.test.mjs        # landing page scripts, Node 18+ and no packages
```

## Changing the landing page

Edit `demo/template.html` (and `demo/byok.js` / `demo/config.js`), then rebuild:

```bash
.venv/bin/python demo/build_demo.py
```

`tests/test_hosting.py` checks that the committed `demo/index.html` is the built one.

If you change what the tool detects, rerun `scripts/demo.py` so the sample report in
`examples/sample-report/` matches, then rebuild the page.

## Style

Small, focused pull requests with a test for each behaviour change. Plain, short sentences in
docs and in the UI.

By contributing you agree that your contribution is licensed under the MIT licence in `LICENSE`.
