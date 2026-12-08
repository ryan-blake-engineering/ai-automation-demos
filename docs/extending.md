# Extending the demos

Each recipe lists the files to touch and the tests to add. After any change, run:

```bash
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest --cov
```

If you changed a prompt, a schema or the model, also run the live tests: `uv run pytest -m live -v`.

## Invoice extractor

### Extract an extra field

Example: the vendor's bank account number.

1. **`invoice_extractor/schema.py`:** add the field to `Invoice`. Use `str | None` so the model can say it is absent, and write a `description`, which the model reads as its instruction.
   ```python
   bank_account: str | None = Field(description="IBAN or account number for payment, as printed.")
   ```
2. **`invoice_extractor/export.py`:** add a heading to `INVOICE_COLUMNS` and the value to the row in `write_xlsx`, in the same position.
3. **`tests/helpers.py`:** add a value to `make_invoice` so the builder still produces a complete invoice.
4. **Tests:** extend `test_spreadsheet_has_invoices_lines_and_a_review_tab` to check the new column, and add a live assertion for a sample that contains the field.

### Add a validation rule

Example: flag invoices over an approval limit.

1. **`invoice_extractor/validation.py`:** write a function that takes an `Invoice` and returns a list of problems, then append it to `RULES`.
   ```python
   APPROVAL_LIMIT = Decimal("5000")


   def approval_limit(invoice: Invoice) -> list[str]:
       total = money(invoice.total)
       if total is not None and total > APPROVAL_LIMIT:
           return [f"Total {total} is over the {APPROVAL_LIMIT} approval limit"]
       return []


   RULES: list[Rule] = [..., approval_limit]
   ```
2. **`tests/unit/test_invoice_validation.py`:** add a test for the rule firing and one for it staying silent at the boundary.

Rules that compare invoices with each other belong beside `pipeline.flag_duplicate`, which `process` calls for each result as it is produced.

### Support another file type

1. **`invoice_extractor/pipeline.py`:** add the suffix to `MEDIA_TYPES` (sent as an attachment) or `TEXT_TYPES` (sent inline). For formats the API does not read directly, such as `.docx` or `.xlsx`, convert to text in `build_content` first.
2. **`tests/unit/test_invoice_pipeline.py`:** add a case to the `build_content` tests.

### Send results somewhere other than a spreadsheet

`pipeline.process` returns a list of `Result` objects. Write a new function alongside those in `export.py` (for example `post_to_accounting(results)`), post only results whose `status` is `ok`, and call it from `cli.py`. Keep the review queue for everything else.

## Inbox triage

### Change teams, review rules or reply style

No code change is needed. Write a policy file and pass it with `--policy`:

```json
{
  "company": "Fernhill Outdoor",
  "routes": { "billing": "Accounts team" },
  "always_human": ["complaint", "account_change", "other", "billing"],
  "guidelines": ["Warm and brief, at most 100 words.", "Never promise a refund."]
}
```

Any key you leave out keeps its default. The file is validated on load against `PolicyFile`: unknown keys, wrong types and unknown category names are rejected with the key at fault, so a typo cannot silently switch a rule off.

### Add a category

1. **`inbox_triage/pipeline.py`:** add the name to the `Category` literal and a default route to `Policy.routes`.
2. **Tests:** add a routing case to `tests/unit/test_inbox.py` and a sample email plus a live assertion.

### Add a risk signal

Example: flag emails from VIP customers.

- **If code can decide it** (a sender on a list, a phrase in the text): add a check in `route`, which receives the `Email` as well as the model's `Triage`. Pass anything client-specific through `Policy`.
- **If it needs judgement** (the customer sounds likely to cancel): add a boolean field to `Triage` with a precise `description`, then add a rule in `route` that reads it.

Either way, add a parametrised case to `test_each_risk_signal_sends_the_email_to_a_person`.

### Read from a real mailbox

Replace `pipeline.find_emails` with a function that returns `Email` objects from IMAP, Gmail or Microsoft Graph. Everything after that point is unchanged. To act on the result, add an exporter that saves each draft to the mailbox's drafts folder; do not add automatic sending without a review step.

## Knowledge-base assistant

### Change answer style or scope

Edit `SYSTEM` in `kb_assistant/assistant.py`. Then run the live tests: the three assertions there (right source, no invented answer, conflicting documents both cited) are the behaviours most likely to regress.

### Handle a larger document set

Loading every document works up to roughly 150,000 tokens. Beyond that:

1. Split documents into sections and index them (embeddings, or keyword search for a first version).
2. In `ask`, retrieve the top sections for the question and pass only those as document blocks.
3. Keep `render` as it is: citations still point at the blocks you passed.

`load_documents` raises a clear error at the limit, so this change is prompted and not silent.

### Support PDFs

In `load_documents`, emit a document block with a `base64` source and `application/pdf` media type for `.pdf` files, as `invoice_extractor.pipeline.build_content` does. Citations then carry page numbers in place of character positions; `render` already reads only the quoted text and title, so it needs no change.

## All demos

### Change the model

Set `DEMO_MODEL`. To change the default, edit `MODEL` in `common/llm.py` and add the model's price to `PRICES` so the cost estimate keeps working. Then run the live tests, since a cheaper model may read a difficult invoice differently.

### Use another provider

The pipelines depend on a function, not on Claude. Write an extractor or classifier with the same signature that calls the other provider and returns the same Pydantic object, and pass it to `process`. The knowledge-base assistant is the exception: its citations rely on an API feature, so another provider would need its own grounding mechanism.

### Add a fourth demo

1. Create `src/automation_demos/<name>/` with `pipeline.py`, `export.py`, `cli.py` and a `__main__.py` copied from a sibling.
2. Register the command under `[project.scripts]` in `pyproject.toml`.
3. Follow the same shape: a schema for the model's answer, an injected model function, deterministic rules, a `Result` with a status, and a static report.
4. Add `tests/unit`, an end-to-end case in `tests/integration/test_cli.py`, sample data and live assertions.
