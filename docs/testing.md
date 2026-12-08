# Testing

There are three layers. The first two are offline and run on every change; the third calls the real API and is run on demand.

| Layer | Folder | What is real | What is replaced | Run with |
|---|---|---|---|---|
| Unit | `tests/unit/` | Validation rules, routing, parsing, exports, citation rendering | The model call (a plain function) | `uv run pytest` |
| Integration | `tests/integration/` | The Anthropic SDK, request building, response parsing, error mapping, the full CLIs | Only the HTTP transport | `uv run pytest` |
| Live | `tests/live/` | Everything, including the model | Nothing | `uv run pytest -m live -v` |

## Offline tests

```bash
uv run pytest --cov
```

No API key or network is needed. Coverage must stay above 90% (branch coverage included), enforced in `pyproject.toml`.

**Unit tests** cover each deterministic rule on its own: every invoice check with passing and failing cases and boundary values, every routing signal, policy validation, email parsing and each export format. They also check that report output escapes anything that came from a document or an email.

**Integration tests** use a real SDK client whose HTTP layer is a function (`helpers.fake_client`). This catches mistakes a stub would hide: a wrongly named request field, a schema the SDK rejects, a response shape parsed incorrectly. They cover:

- the request the SDK actually sends (model, schema, attachment type, beta header);
- every error path: 400, 401, 403, 404, 429, 500, 529, network failure, missing credentials, and replies that are declined, cut off or malformed, for both structured and free-text calls;
- each command-line tool end to end on the sample folders, including exit codes and the files written.

## Live tests

```bash
export ANTHROPIC_API_KEY=sk-...
uv run pytest -m live -v
```

These run each pipeline once on the sample data and assert the behaviour the samples were designed to show, for example:

- the misprinted invoice total is copied as printed and then caught by validation;
- the delivery note is not treated as an invoice;
- the email containing instructions to the assistant is flagged and its draft makes no promise;
- a question the documents do not answer gets no invented answer;
- two documents that disagree are both cited.

They are skipped automatically when no key is set, and excluded from the default run because they cost money and depend on model behaviour, which can vary. Treat a failure as a prompt to look, not as proof of a bug: read the output, then decide whether the prompt, the schema or the assertion needs to change.

Run them when you change a prompt, a schema, a field description, the model or the effort level.

## Writing tests

- Build inputs with `helpers.make_invoice(...)` and `helpers.make_triage(...)`. Both return a valid object; pass keyword overrides for the one thing under test.
- For pipeline tests, pass a function as the extractor or classifier. Raise `llm.LLMError` from it to simulate a failed call.
- For anything that touches the SDK, use `helpers.fake_client(handler)` with `helpers.message_body(...)` and `helpers.error_body(...)`.
- For CLI tests, use the `serve` fixture in `tests/integration/test_cli.py`, which points the CLI's client at a handler and records the requests.
- When you add a sample file meant to show a behaviour, add a live assertion for it.

## Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` and every pull request, as four parallel jobs:

1. **Lint and format** with ruff. Problems are annotated on the changed lines of the pull request.
2. **Type check** with mypy in strict mode.
3. **Tests** on Python 3.12 and 3.13 with coverage. A results table is written to the run summary, and the JUnit and coverage files are kept as artifacts.
4. **Build**: the wheel is built, installed into a clean environment, and each command is started.

On `main`, once all four pass, a final job publishes the test count and coverage percentage to a `badges` branch, which the README badges read. `tools/ci_report.py` produces both the summary and the badge data, and has its own unit tests.

Installs use the lock file and fail if it is out of date. A newer push cancels a run still in progress for the same branch.

The live tests have their own workflow, `live.yml`, started by hand from the Actions tab. It needs a repository secret named `ANTHROPIC_API_KEY` and lets you choose the model, which makes it a quick way to compare models on the same samples.
