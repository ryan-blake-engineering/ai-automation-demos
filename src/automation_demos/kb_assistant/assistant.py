"""Answer questions from a folder of company documents, with a quoted source for every claim."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anthropic
from anthropic.types.beta import BetaMessage

from automation_demos.common import llm

SYSTEM = """You answer staff and customer questions for a company using only the attached documents.

- Base every statement on the documents and cite the passage it comes from.
- If the documents do not answer the question, say so plainly and suggest who to ask. Do not fill gaps from general knowledge.
- If documents disagree, say so and cite both.
- Keep answers short: a direct answer first, then any conditions or exceptions.
- Write plain text with no Markdown.

Begin your reply with exactly one of these lines, then a blank line, then the answer:
Status: answered
Status: partly answered
Status: not in documents

Use "not in documents" whenever the documents do not answer what was asked, even if they \
mention something related."""

# The model declares coverage itself because citations alone are not a reliable signal:
# it may quote a related passage while explaining that the question is not answered.
# Tolerates the emphasis marks and full stop the model sometimes adds despite the instruction.
STATUS_LINE = re.compile(
    r"\A\s*[*_]*Status:[*_]*\s*(answered|partly answered|not in documents)[ \t*_.]*\n*", re.IGNORECASE
)
MARKDOWN_HEADING = re.compile(r"#{1,6}\s")
COVERAGE = {"answered": "full", "partly answered": "partial", "not in documents": "none"}

MAX_TOTAL_CHARS = 600_000  # roughly 150k tokens; beyond this, switch to retrieval instead of loading everything


@dataclass
class Source:
    number: int
    document: str
    quote: str


@dataclass
class Answer:
    """One answer, the passages it cites, and how far the documents covered the question."""

    question: str
    text: str = ""
    sources: list[Source] = field(default_factory=list)
    error: str | None = None
    # What the model declared: "full", "partial" or "none". None if it gave no status line.
    coverage: str | None = None

    @property
    def label(self) -> str:
        """How the answer should be presented to a reader."""
        if self.error:
            return "failed"
        if self.coverage == "none":
            return "not in the documents"
        if not self.sources:
            # Claims an answer but quotes nothing: treat as unverified whatever the model declared.
            return "no source found"
        return "partly covered" if self.coverage == "partial" else "sourced"

    @property
    def grounded(self) -> bool:
        """True when the answer is backed by at least one quoted passage."""
        return self.label in {"sourced", "partly covered"}


def load_documents(folder: Path) -> list[dict[str, Any]]:
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".md", ".txt"} and p.name != "questions.txt")
    if not paths:
        raise ValueError(f"No .md or .txt documents in {folder}")
    blocks: list[dict[str, Any]] = []
    total = 0
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        total += len(text)
        blocks.append(
            {
                "type": "document",
                "source": {"type": "text", "media_type": "text/plain", "data": text},
                "title": path.name,
                "citations": {"enabled": True},
            }
        )
    if total > MAX_TOTAL_CHARS:
        raise ValueError(
            f"Documents total {total:,} characters, over the {MAX_TOTAL_CHARS:,} limit for loading in full. "
            "Split the folder or add a retrieval step."
        )
    # The documents are identical on every question, so cache them: repeat questions
    # within a few minutes read the documents at a fraction of the input price.
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def clean_quote(cited_text: str) -> str:
    """Tidy a cited passage for display: drop Markdown heading lines and collapse whitespace."""
    lines = [line.strip() for line in cited_text.splitlines()]
    return " ".join(line for line in lines if line and not MARKDOWN_HEADING.match(line))


def render(question: str, response: BetaMessage) -> Answer:
    """Turn the response's text blocks and citations into text with [n] markers and a source list."""
    answer = Answer(question=question)
    numbers: dict[tuple[str, str], int] = {}
    parts: list[str] = []
    first = True
    for block in response.content:
        if block.type != "text":
            continue
        text = block.text
        if first:
            first = False
            match = STATUS_LINE.match(text)
            if match:
                answer.coverage = COVERAGE[match.group(1).lower()]
                text = text[match.end() :]
        markers = []
        for citation in getattr(block, "citations", None) or []:
            # Document citations carry a title and index; other citation kinds are labelled generically.
            title = (
                getattr(citation, "document_title", None) or f"document {getattr(citation, 'document_index', 0) + 1}"
            )
            key = (title, clean_quote(citation.cited_text))
            if key not in numbers:
                numbers[key] = len(numbers) + 1
                answer.sources.append(Source(numbers[key], key[0], key[1]))
            marker = f"[{numbers[key]}]"
            if marker not in markers:
                markers.append(marker)
        if markers:
            stripped = text.rstrip()
            text = stripped + " " + "".join(markers) + text[len(stripped) :]
        parts.append(text)
    answer.text = "".join(parts).strip()
    return answer


def ask(client: anthropic.Anthropic, documents: list[dict[str, Any]], question: str, usage: llm.Usage) -> Answer:
    try:
        response = llm.create(
            client, system=SYSTEM, content=[*documents, {"type": "text", "text": question}], usage=usage
        )
    except llm.LLMError as exc:
        return Answer(question=question, error=str(exc))
    return render(question, response)
