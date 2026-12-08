# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Security

- Text from documents and emails can no longer run as a spreadsheet formula. The invoice workbook stores it as plain text, and the triage CSV prefixes it with an apostrophe.

### Fixed

- Control characters in extracted text, such as form feeds from PDFs, no longer stop the spreadsheet from being written.
- Invoices with no printed subtotal are now checked: line items plus tax must account for the total.
- Amounts that are not finite or are implausibly large are reported for review. Previously they raised an error that stopped the run.
- Dates must be plain `YYYY-MM-DD`; compact and week-number forms are rejected. Whitespace-only required fields count as missing, and currency must be a three-letter code.
- An unreadable file is recorded as a failed item and the batch continues.
- Duplicate detection ignores spacing and punctuation, so `INV 2041` matches `INV-2041`.
- A structured reply that is cut off, declined or malformed is now recorded against that item and the batch continues. Previously it stopped the whole run before any output was written.

## [0.1.0] - 2026-12-08

### Added

- Invoice extractor: structured extraction from PDF, image and text files, with deterministic validation, duplicate detection, a spreadsheet export and an HTML report.
- Inbox triage: classification, draft replies and rule-based routing, with a JSON policy file for client-specific settings.
- Knowledge-base assistant: answers from a document folder with quoted, numbered sources and an explicit "not in the documents" outcome.
- Shared API wrapper with error mapping, token accounting and a cost estimate.
- Offline unit and integration tests, opt-in live behaviour tests, and CI for linting, type checking, tests, package build and security scanning.
