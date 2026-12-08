"""Shared builders for tests. Everything here is offline."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic
import httpx2

from automation_demos.inbox_triage.pipeline import Triage
from automation_demos.invoice_extractor.schema import Invoice, LineItem

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def make_invoice(**overrides: Any) -> Invoice:
    """A clean, internally consistent invoice. Override fields to create a faulty one."""
    base: dict[str, Any] = {
        "document_type": "invoice",
        "vendor_name": "Harbour Office Supplies",
        "vendor_tax_id": "91-5550142",
        "invoice_number": "INV-2041",
        "invoice_date": "2026-11-03",
        "due_date": "2026-12-03",
        "po_number": "PO-88213",
        "currency": "USD",
        "line_items": [
            LineItem(description="Copy paper", quantity=6, unit_price=42.50, amount=255.00),
            LineItem(description="Toner", quantity=4, unit_price=89.00, amount=356.00),
            LineItem(description="Chair", quantity=2, unit_price=315.00, amount=630.00),
        ],
        "subtotal": 1241.00,
        "tax": 105.49,
        "total": 1346.49,
        "uncertain_fields": [],
        "notes": None,
    }
    base.update(overrides)
    return Invoice(**base)


def make_triage(**overrides: Any) -> Triage:
    """A routine support email triage. Override fields to create a risky one."""
    base: dict[str, Any] = {
        "category": "technical_support",
        "urgency": "normal",
        "summary": "CSV export is empty.",
        "customer_name": "Tomas",
        "reference": "77214",
        "requested_action": "Fix export",
        "mentions_money_or_legal": False,
        "instructs_the_assistant": False,
        "draft_reply": "Hi Tomas, thanks for the details.",
    }
    base.update(overrides)
    return Triage(**base)


def message_body(
    text: str = "", *, stop_reason: str = "end_turn", content: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """A Messages API response body."""
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": content if content is not None else [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1200, "output_tokens": 300},
    }


def error_body(kind: str, message: str) -> dict[str, Any]:
    return {"type": "error", "error": {"type": kind, "message": message}}


def fake_client(handler: Callable[[httpx2.Request], httpx2.Response]) -> anthropic.Anthropic:
    """A real SDK client whose HTTP layer is replaced by `handler`. No network, no retries."""
    return anthropic.Anthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )


def json_of(request: httpx2.Request) -> dict[str, Any]:
    return json.loads(request.content)
