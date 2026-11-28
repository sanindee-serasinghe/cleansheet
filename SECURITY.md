# Security policy

## Supported code

Phases 1 to 3 are the published code: CSV loading, profiling, issue detection, and the quality report. Fixes belong on the `main` branch.

## Reporting a vulnerability

Please do not open a public GitHub issue for a security problem. Do not paste real customer files, emails, or other personal data into an issue, a pull request, or a commit.

Use GitHub private vulnerability reporting (the repository **Security** tab, then **Report a vulnerability**). If that action is missing, enable private vulnerability reporting in the repository settings. There is no separate security email for this project.

## Data and secrets

CleanSheet has no API keys and no database. An uploaded CSV stays in the Streamlit session on the machine that is running the app. It is not written to disk, not logged on purpose, and not sent to a hosted service by this code.

- Do not commit real personal data. The files in `sample_data/` are synthetic.
- `.streamlit/secrets.toml` is gitignored. This project does not need a secrets file.
- CI is not given any credentials beyond the default `GITHUB_TOKEN` used by the workflows.

## What the workflows check

- `ci.yml` runs ruff and pytest on Python 3.11 and 3.12.
- `codeql.yml` analyses Python and GitHub Actions.
- `gitleaks.yml` scans the git history for committed secrets.
- Dependabot opens update pull requests for pip and GitHub Actions.
