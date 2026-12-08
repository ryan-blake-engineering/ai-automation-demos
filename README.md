# AI automation demos

[![CI](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/ryan-blake-engineering/ai-automation-demos/badges/tests.json)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/ryan-blake-engineering/ai-automation-demos/badges/coverage.json)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/ryan-blake-engineering/ai-automation-demos/actions/workflows/codeql.yml)
[![Python 3.12 | 3.13](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue?logo=python&logoColor=white)](pyproject.toml)
[![Types: mypy strict](https://img.shields.io/badge/types-mypy%20strict-blue)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](.pre-commit-config.yaml)
[![License: MIT](https://img.shields.io/github/license/ryan-blake-engineering/ai-automation-demos)](LICENSE)

Three small, working examples of business automation built on Claude. Each follows the same rule: **the model reads and drafts, plain code checks and decides, and a person sees anything uncertain.**

| Demo | What it does | Output |
|---|---|---|
| [Invoice extractor](#invoice-extractor) | Reads a folder of invoices (PDF, image or text) into structured data, then checks arithmetic, dates, required fields and duplicates | Spreadsheet with a review tab, HTML summary |
| [Inbox triage](#inbox-triage) | Classifies support emails, drafts replies, and routes each to a team under fixed rules | CSV, HTML summary with drafts |
| [Knowledge-base assistant](#knowledge-base-assistant) | Answers questions from a folder of company documents, quoting the passage behind each answer | Terminal answers, HTML summary |

All sample data is invented.

## Contents

- [Quick start](#quick-start)
- [Using each demo](#using-each-demo)
- [Configuration](#configuration)
- [Development](#development)
- [Project layout](#project-layout)
- [Quality gates](#quality-gates)
- Further reading: [architecture](docs/architecture.md), [extending](docs/extending.md), [testing](docs/testing.md), [contributing](CONTRIBUTING.md)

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

## Development

| Task | Command | With make |
|---|---|---|
| Install | `uv sync` | `make install` |
| Offline tests with coverage | `uv run pytest --cov` | `make test` |
| Lint and format check | `uv run ruff check . && uv run ruff format --check .` | `make lint` |
| Auto-format | `uv run ruff format . && uv run ruff check --fix .` | `make format` |
| Type check | `uv run mypy` | `make typecheck` |
| All three checks above | run them in turn | `make check` |
| Build the package | `uv build` | `make build` |
| Live behaviour tests (paid) | `uv run pytest -m live -v` | `make live` |
| Regenerate sample PDFs | `uv run python tools/make_sample_invoices.py` | `make samples` |
| Install Git hooks | `uv run pre-commit install` | `make hooks` |

The offline suite needs no API key and no network, and must stay above 90% coverage.

Run the live tests after changing a prompt, a schema or the model: they are the only tests that exercise the model's actual behaviour. See [testing](docs/testing.md).

To run the checks automatically before every commit, install the Git hooks once: `uv run pre-commit install`.

## Quality gates

Every pull request, and every commit on `main`, goes through the same automated checks. `main` is protected: changes arrive only by pull request, and a pull request cannot be merged until the checks pass.

| Gate | Tool | What it enforces |
|---|---|---|
| Lint and format | ruff | Style, import order, common bug patterns, consistent formatting |
| Types | mypy, strict mode | Every function is annotated and type-correct |
| Tests | pytest on Python 3.12 and 3.13 | All offline tests pass with at least 90% line and branch coverage |
| Package build | uv build | The wheel builds, installs into a clean environment, and each command starts |
| Security scan | CodeQL | No known vulnerability patterns, checked on each change and weekly |
| Dependencies | Dependabot | Weekly update proposals for Python packages and workflow actions |
| Lock file | uv | `uv.lock` matches `pyproject.toml`, so installs are reproducible |

The workflows are in [`.github/workflows/`](.github/workflows):

- **`ci.yml`** runs the first four gates in parallel, writes a results table to the run summary, and on `main` publishes the test-count and coverage figures shown in the badges above.
- **`codeql.yml`** runs the security scan.
- **`live.yml`** runs the paid behaviour tests against the real API. It is started by hand and needs an `ANTHROPIC_API_KEY` repository secret.
- **`release.yml`** builds the package and publishes a GitHub release when a version tag such as `v0.2.0` is pushed.

The tests and coverage badges are generated by CI itself from the latest `main` run, with no third-party service. See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch, commit and release workflow.

## Project layout

```
src/automation_demos/
  common/              shared Claude API wrapper (llm.py) and HTML report helpers (html.py)
  invoice_extractor/   schema.py, pipeline.py, validation.py, export.py, cli.py
  inbox_triage/        pipeline.py (schema, policy, routing), export.py, cli.py
  kb_assistant/        assistant.py (loading, asking, citations), cli.py
samples/               invented invoices, emails and policy documents
tests/
  unit/                pure logic, model replaced by stubs
  integration/         real SDK and CLIs against a fake HTTP server
  live/                real API, opt-in
tools/                 sample-data generator, CI reporting script
.github/               workflows, Dependabot config, issue and pull request templates
docs/                  architecture, extending, testing
```

## Limitations

- These are demonstrations, not hardened products: there is no queueing, persistence, authentication or audit trail.
- Batches run one item at a time. For thousands of documents, use the Message Batches API or add concurrency.
- The cost shown is an estimate from token counts and list prices. A call whose reply could not be parsed is billed but not counted.
- Model output varies between runs. The deterministic checks and the live tests exist to catch when it varies in a way that matters.

## License

[MIT](LICENSE)
