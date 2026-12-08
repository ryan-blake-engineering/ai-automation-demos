# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- A structured reply that is cut off, declined or malformed is now recorded against that item and the batch continues. Previously it stopped the whole run before any output was written.

## [0.1.0] - 2026-12-08

### Added

- Invoice extractor: structured extraction from PDF, image and text files, with deterministic validation, duplicate detection, a spreadsheet export and an HTML report.
- Inbox triage: classification, draft replies and rule-based routing, with a JSON policy file for client-specific settings.
- Knowledge-base assistant: answers from a document folder with quoted, numbered sources and an explicit "not in the documents" outcome.
- Shared API wrapper with error mapping, token accounting and a cost estimate.
- Offline unit and integration tests, opt-in live behaviour tests, and CI for linting, type checking, tests, package build and security scanning.
