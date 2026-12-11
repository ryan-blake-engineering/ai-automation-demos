# AI automation demos

[![CI](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/ryan-blake-engineering/ai-automation-demos/badges/tests.json)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/ryan-blake-engineering/ai-automation-demos/badges/coverage.json)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/ryan-blake-engineering/ai-automation-demos)](LICENSE)

Three working tools that take repetitive document and inbox work off a team's desk, built on Claude. Each one follows the same rule: **the model reads and drafts, plain code checks and decides, and a person sees anything uncertain.**

![Invoice extraction report: six documents read, two ready to post, three flagged for review, one recognised as not an invoice](docs/images/invoices.png)

*A real run on the sample folder. Two invoices are ready to post. The other four are held back with the reason: a misprinted total, a duplicate, a missing invoice number, and a delivery note that is not an invoice.*

## What each tool does

| Tool | The problem | What you get | Measured cost |
|---|---|---|---|
| [Invoice extractor](#invoice-extractor) | Someone retypes supplier invoices into a spreadsheet and errors slip through | Every invoice as structured rows, with arithmetic, dates and duplicates checked and a review list of anything that fails | About $2.20 per 100 documents |
| [Inbox triage](#inbox-triage) | A shared support inbox where urgent and risky emails wait behind routine ones | Each email classified, routed to the right team and given a draft reply, with refunds, complaints and anything suspicious sent to a person | About $1.10 per 100 emails |
| [Knowledge-base assistant](#knowledge-base-assistant) | Staff ask the same policy questions and answers vary by who is asked | Answers taken only from your own documents, each with the exact passage quoted, and a plain "not in the documents" when they do not say | About $0.70 per 100 questions |

Costs are from the sample runs below on Claude Opus 5.5 at list prices in December 2026. A smaller model costs a fraction of this; see [Configuration](#configuration).

All sample data is invented.

## See the results without running anything

These files are the unedited output of one run against the real API.

| Tool | Report | Data |
|---|---|---|
| Invoice extractor | [invoices-report.html](docs/examples/invoices-report.html) | [invoices.xlsx](docs/examples/invoices.xlsx) |
| Inbox triage | [inbox-report.html](docs/examples/inbox-report.html) | [triage.csv](docs/examples/triage.csv) |
| Knowledge-base assistant | [kb-report.html](docs/examples/kb-report.html) | |

GitHub shows HTML files as source, so download a report and open it to see it as below.

**Inbox triage.** Seven emails: two drafts ready to send, four held for a person with the reasons, one archived as spam. The email that tries to instruct the assistant to approve a refund is flagged, and its draft promises nothing.

![Inbox triage report: seven emails with category, urgency, team and next step, and the first email's draft reply](docs/images/inbox.png)

**Knowledge-base assistant.** Each statement carries a numbered source with the quoted passage. One of the six sample questions is not covered by the documents, and the assistant says so.

![Knowledge-base assistant report: an answer about returning a tent, with numbered quoted sources](docs/images/kb.png)

## Contents

- [Quick start](#quick-start)
- [Using each demo](#using-each-demo)
- [Configuration](#configuration)
- [How it is built and tested](#how-it-is-built-and-tested)
- [Limitations](#limitations)
- [About](#about)

## Quick start

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), and an Anthropic API key.

```bash
uv sync                           # install into .venv
export ANTHROPIC_API_KEY=sk-...   # your own key

uv run invoice-extractor          # samples/invoices -> output/invoices/
uv run inbox-triage               # samples/inbox    -> output/inbox/
uv run kb-assistant               # samples/kb       -> output/kb/
```

Each command prints progress, token use and an estimated cost, and writes a self-contained `report.html` you can open in any browser.

To check the install without spending anything, run the offline tests: `uv run pytest`.

## Using each demo

### Invoice extractor

```bash
uv run invoice-extractor path/to/invoices --out path/to/output
```

- **Input:** a folder of `.pdf`, `.png`, `.jpg`, `.jpeg`, `.txt`, `.md` or `.eml` files, up to 20 MB each. Subfolders are ignored.
- **Output:** `invoices.xlsx` with three sheets (Invoices, Line items, Needs review) and `report.html`.
- **Statuses:** `ok` (passed every check), `needs review` (a check failed; the reason is listed), `skipped` (not an invoice), `failed` (the model call failed; the reason is listed).

The sample folder is built to exercise each path: a clean invoice, one with a misprinted total, a re-sent duplicate, a delivery note, and an emailed invoice with no invoice number.

### Inbox triage

```bash
uv run inbox-triage path/to/emails --out path/to/output --policy policy.json
```

- **Input:** a folder of `.eml` files as exported from a mail client (encoded headers, HTML and multipart messages are handled), or `.txt` files with `From:` and `Subject:` headers followed by the body.
- **Output:** `triage.csv` and `report.html`, showing each email's category, urgency, team, next step and draft reply.
- **Next steps:** `review draft and send`, `human decides` (with the reasons), `archive` (spam with no risk signal), `failed`.
- **Policy file (optional):** company name, which team owns each category, which categories always need a person, and reply guidelines. See [`samples/inbox-policy.example.json`](samples/inbox-policy.example.json). Keys you leave out keep their defaults; a misspelt key or a wrong type stops the run with the key named.

Nothing is ever sent. The tool produces drafts and a routing decision for a person or a downstream system to act on.

### Knowledge-base assistant

```bash
uv run kb-assistant --docs path/to/docs "What is our refund window?" "Who approves discounts?"
```

- **Input:** a folder of `.md` or `.txt` documents, and one or more questions. With no questions given, it reads them from `questions.txt` in the same folder, one per line.
- **Output:** each answer in the terminal with numbered sources and the quoted passage, plus `report.html`.
- **Labels:** `sourced` (answered, with at least one quoted passage), `partly covered` (the documents answer part of it), `not in the documents` (the assistant says so and does not guess), `no source found` (an answer with no quoted passage, to be treated as unverified), `failed`.
- **Limit:** documents are loaded whole, up to about 600,000 characters in total. Larger sets need a retrieval step; see [extending](docs/extending.md#knowledge-base-assistant).

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Run completed. Individual items may still be flagged or failed; check the report. |
| 1 | Items were attempted and every one failed. |
| 2 | Nothing was attempted: bad arguments, empty folder, or missing or rejected credentials. |

## Configuration

Set these as environment variables. `.env.example` lists them.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | API credentials. Required for real runs and live tests. |
| `DEMO_MODEL` | `claude-opus-5-5` | Model ID. `claude-haiku-5-5` is far cheaper for high volume. |
| `DEMO_EFFORT` | `medium` | Reasoning effort: `low`, `medium`, `high`, `xhigh` or `max`. Higher levels cost more and are slower. |
| `DEMO_FALLBACKS` | `1` | If a request is declined by a safety filter, retry it on a fallback model (beta feature). `0` disables. |

## How it is built and tested

[![CodeQL](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/codeql.yml)
[![Python 3.12 | 3.13](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue?logo=python&logoColor=white)](pyproject.toml)
[![Types: mypy strict](https://img.shields.io/badge/types-mypy%20strict-blue)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](.pre-commit-config.yaml)

- **One pattern throughout.** A schema constrains what the model returns, ordinary code applies the business rules, and nothing is posted or sent without a person. See [architecture](docs/architecture.md).
- **Untrusted input is treated as such.** Documents and emails cannot run as formulas or scripts in the outputs, and an email that tries to instruct the assistant is flagged by the model and by a separate check in code. See [SECURITY.md](SECURITY.md).
- **Three layers of tests.** Unit tests for every rule, integration tests that run the real SDK against a fake HTTP server, and live tests that check the model's behaviour on the samples. See [testing](docs/testing.md).
- **Protected `main`.** Changes arrive by pull request and merge only when lint, strict type checking, tests on two Python versions and a package build all pass. See [development](docs/development.md).
- **Made to be changed.** Adding a field, a rule, a category or a fourth tool is a documented recipe. See [extending](docs/extending.md).

## Limitations

- These are demonstrations, not hardened products: there is no queueing, persistence, authentication or audit trail.
- Batches run one item at a time. For thousands of documents, use the Message Batches API or add concurrency.
- The cost shown is an estimate from token counts and list prices. A call whose reply could not be parsed is billed but not counted.
- Model output varies between runs. The deterministic checks and the live tests exist to catch when it varies in a way that matters.

## About

Built by [Ryan Blake](https://github.com/ryan-blake-engineering), a software engineer who builds AI automation, integrations and migrations for businesses. These tools are starting points: each client project connects the same pattern to a real mailbox, accounting system or document store. To discuss one, get in touch on [LinkedIn](https://www.linkedin.com/in/ryan-blake-tech/) or open an issue.

## License

[MIT](LICENSE)
