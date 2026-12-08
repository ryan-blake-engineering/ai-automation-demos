# Security

## Reporting a problem

Please report security issues privately through GitHub's "Report a vulnerability" button on the Security tab of this repository, not in a public issue. You should get a reply within a week.

## What this project does to stay safe

- **No secrets in the repository.** API keys are read from the environment; `.env` is ignored by Git, and a pre-commit hook blocks private keys.
- **Untrusted input.** Documents and emails are treated as data. Model output that decides anything passes through fixed rules first, and nothing is sent or posted automatically. See [docs/architecture.md](docs/architecture.md#input-is-untrusted).
- **Output escaping.** Every value from a document, an email or the model is HTML-escaped in reports, and the reports contain no scripts. In the spreadsheet and CSV exports the same values are stored as text, so a value such as `=HYPERLINK(...)` cannot run as a formula.
- **Automated checks.** CodeQL scans each change and weekly; Dependabot proposes dependency and workflow updates; workflows run with read-only permissions unless a job needs more.
