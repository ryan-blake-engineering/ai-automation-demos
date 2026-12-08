# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-08

First release. The entries under Security, Changed and Fixed come from an independent review carried out before tagging.

### Added

- Invoice extractor: structured extraction from PDF, image and text files, with deterministic validation, duplicate detection, a spreadsheet export and an HTML report.
- Inbox triage: classification, draft replies and rule-based routing, with a JSON policy file for client-specific settings.
- Knowledge-base assistant: answers from a document folder with quoted, numbered sources and an explicit "not in the documents" outcome.
- Shared API wrapper with error mapping, token accounting and a cost estimate.
- Offline unit and integration tests, opt-in live behaviour tests, and CI for linting, type checking, tests, package build and security scanning.
- Screenshots and the unedited outputs of a real run, under `docs/images` and `docs/examples`.
- `docs/development.md`, holding the commands, quality gates and project layout that were in the README.

### Security

- Text from documents and emails can no longer run as a spreadsheet formula. The invoice workbook stores it as plain text, and the triage CSV prefixes it with an apostrophe.

### Changed

- The README opens with what each tool does, what it costs to run and what the output looks like.
- Inbox routing no longer depends only on the model's own flags. The email's text is also searched for money, legal and prompt-injection phrases, and the draft for wording that promises a refund or credit.
- Spam that carries a risk signal goes to a person instead of being archived.
- Policy files are validated strictly: unknown keys and wrong types are errors.

### Fixed

- The cost estimate prices each call by the model that answered it, charges cache writes and reads at their own rates, and applies Haiku 5.5's higher rate for prompts over 100,000 tokens.
- The knowledge-base status line is recognised when the model adds emphasis marks or a full stop.
- Quoted passages keep lines that start with `#` but are not headings.
- An empty `questions.txt` exits with code 2 and a message instead of code 1.
- Missing credentials are reported before any progress output.
- `--help` describes every argument and its default.
- Emails with encoded headers, quoted-printable or base64 bodies, HTML-only content or multiple parts are now decoded. Previously the raw encoded text was sent to the model.
- A text email whose first line contains a colon no longer loses that line.
- Control characters in extracted text, such as form feeds from PDFs, no longer stop the spreadsheet from being written.
- Invoices with no printed subtotal are now checked: line items plus tax must account for the total.
- Amounts that are not finite or are implausibly large are reported for review. Previously they raised an error that stopped the run.
- Dates must be plain `YYYY-MM-DD`; compact and week-number forms are rejected. Whitespace-only required fields count as missing, and currency must be a three-letter code.
- An unreadable file is recorded as a failed item and the batch continues.
- Duplicate detection ignores spacing and punctuation, so `INV 2041` matches `INV-2041`.
- A structured reply that is cut off, declined or malformed is now recorded against that item and the batch continues. Previously it stopped the whole run before any output was written.
