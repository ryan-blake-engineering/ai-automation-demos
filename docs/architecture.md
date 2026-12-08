# Architecture

## The pattern

All three demos have the same four stages:

```
 input files ──> model step ──> deterministic step ──> outputs
                 (reads and     (validates, routes,     (spreadsheet, CSV,
                  drafts)        decides who reviews)    HTML report)
```

The split is deliberate:

- **The model step** does what is hard to code: reading a layout it has never seen, judging the tone of an email, finding the relevant passage. Its output is constrained to a schema, so a reply either parses into typed fields or is recorded as a failed item.
- **The deterministic step** does what must be predictable: arithmetic, business rules, routing. It is ordinary code with ordinary unit tests, and no prompt can change its answer.
- **A person** sees anything the deterministic step flags. Nothing is posted to a ledger or sent to a customer automatically.

## Modules

| Module | Responsibility | Depends on |
|---|---|---|
| `common/llm.py` | The only place that calls the Claude API. Model choice, structured and free-text calls, error mapping, token accounting. | Anthropic SDK |
| `common/html.py` | Self-contained HTML report building blocks. No scripts, no external requests. | standard library |
| `*/pipeline.py`, `kb_assistant/assistant.py` | The model step and the batch loop for one demo. | `common/llm.py` |
| `invoice_extractor/validation.py` | Invoice checks as a list of small rule functions. | nothing but the schema |
| `*/export.py`, `kb_assistant/cli.py` | Turn results into files. | `common/html.py`, openpyxl |
| `*/cli.py` | Argument parsing, wiring and exit codes. | everything above |

## Design decisions

### The model call is injected

`invoice_extractor.pipeline.process` takes an `Extractor` (`Callable[[Path], Invoice]`) and `inbox_triage.pipeline.process` takes a `Classifier` (`Callable[[Email], Triage]`). Production code passes `claude_extractor(...)` or `claude_classifier(...)`; tests pass a plain function. This keeps the batch logic testable without mocking, and means another model provider can be swapped in by writing one function.

### Structured outputs, not parsed prose

Extraction and triage use the API's structured-output feature with a Pydantic schema, so the response is guaranteed to parse and each field arrives with its type. Field descriptions in the schema double as instructions to the model. The schema is the contract between the model step and the deterministic step.

### The model copies; code computes

The invoice prompt tells the model to copy values as printed and never to correct arithmetic. If the model "helpfully" fixed a misprinted total, the validation would have nothing to catch. Amounts are compared as two-decimal `Decimal` values with a one-cent tolerance, so binary floating-point noise never raises a false alarm.

### Input is untrusted

Emails and documents come from outside the organisation and may contain text aimed at the model. Three layers handle this:

1. The system prompt states that the content is data, not instructions.
2. The triage schema has an `instructs_the_assistant` flag so the model reports an attempt.
3. Routing rules send anything flagged to a person. They also search the email's own subject and body for money, legal and "instructions to an AI" phrases, and the draft for wording that promises a refund or credit, so a flag the model missed does not by itself release a draft.

The third layer is the one that matters most, because it does not rely on the model resisting. It is a backstop and not a guarantee: a phrase list catches the common wording, not every rewording. That is why every draft is reviewed by a person before it is sent, and why nothing is sent automatically.

### Two kinds of failure

`common/llm.py` maps every SDK exception onto one of two types:

| Type | Meaning | Handling |
|---|---|---|
| `LLMError` | This item failed: rate limit after retries, server error, bad request, or a reply that was declined, cut off or did not match the schema. | Recorded against the item; the batch continues. |
| `ConfigError` | Nothing can work: credentials missing or rejected. | The run stops at once with exit code 2. |

Any other exception is a bug and is allowed to surface with a traceback.

The SDK already retries rate limits, timeouts and server errors with backoff; the client raises its retry count to 4 for unattended batches. No custom retry loop is layered on top.

### Citations come from the API, not the prompt

The knowledge-base assistant passes documents with the API's citation feature enabled. Each cited span in the response carries the exact quoted text and the document it came from, which the API guarantees to be a real passage. Asking the model to "quote its sources" in prose gives no such guarantee. The model also declares on its first line whether the documents answered the question, because a citation alone does not prove it: the model may quote a related passage while explaining that the answer is missing. The label shown to the reader combines both signals. A declared "not in documents" is shown as such, and an answer that quotes nothing is labelled `no source found` whatever the model declared.

### Prompt caching

In the knowledge-base assistant the documents are identical for every question, so the last document block is marked as a cache breakpoint. Later questions read the documents from cache at a fraction of the input price. Short document sets fall under the minimum cacheable size and are simply not cached.

### Reports are static files

Each run writes a single HTML file with inline CSS and no JavaScript. It can be emailed, archived or opened offline, and every value that came from a document, an email or the model is HTML-escaped.

## What a production version would add

- A queue and worker pool, or the Message Batches API, for volume.
- Persistence of results and reviewer decisions, with an audit trail.
- Connectors in place of folders: a mailbox, an accounting system, a document store.
- A review interface in place of a spreadsheet tab.
- A scheduled run of the live tests against a larger, client-specific sample set.
