# watchlists/

Put your own watch lists here, one YAML file each, shaped like `../examples/watchlist.yaml`
(a `client:` section naming who the report is for, then the competitors and their pages).
`competitorspy run-all --configs-dir watchlists` reads every `*.yaml` / `*.yml` file in this
folder, and so does the optional weekly GitHub Actions job (`.github/workflows/weekly.yml`)
once you switch it on in your own fork.

This folder ships empty on purpose. Nothing in this repository crawls a real website.

Before adding a competitor page, check that site's terms of use and robots.txt, and use
`rate_limit_seconds: 10` or more for real sites.
