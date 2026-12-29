Real client configs go here, one YAML file per client, in the same shape as
`../examples/client.yaml` (a `client:` section with id, name, report email and plan, then the
competitors). The weekly job (`.github/workflows/weekly.yml`, or the Docker image) reads only
this folder.

Before adding a competitor page, check that site's terms of use and robots.txt. Use
`rate_limit_seconds: 10` or more for real sites.
