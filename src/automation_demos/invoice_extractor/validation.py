"""Deterministic checks on extracted invoices.

Each rule is a small function that takes an Invoice and returns a list of
human-readable problems. Anything a rule returns sends the invoice to a person.
To add a check, write a function with the same signature and append it to RULES.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from .schema import Invoice

Rule = Callable[[Invoice], list[str]]

CENT = Decimal("0.01")
REQUIRED_FIELDS = ("vendor_name", "invoice_number", "invoice_date", "currency", "total")
MAX_AMOUNT = 1e12  # beyond any real invoice, and safely inside Decimal's precision
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CURRENCY_CODE = re.compile(r"[A-Za-z]{3}")


def usable(value: float) -> bool:
    """True for a finite amount of plausible size. JSON can carry NaN, infinity and 1e30."""
    return math.isfinite(value) and abs(value) < MAX_AMOUNT


def money(value: float | None) -> Decimal | None:
    """Convert a model-supplied float to an exact two-decimal amount, or None if it is absent or unusable."""
    return None if value is None or not usable(value) else Decimal(str(value)).quantize(CENT)


def parse_date(value: str | None) -> date | None:
    """A calendar date written as YYYY-MM-DD; any other form is rejected."""
    if not value or not ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def required_fields(invoice: Invoice) -> list[str]:
    def missing(value: object) -> bool:
        return value is None or (isinstance(value, str) and not value.strip())

    issues = [f"Missing {name.replace('_', ' ')}" for name in REQUIRED_FIELDS if missing(getattr(invoice, name))]
    if invoice.currency and invoice.currency.strip() and not CURRENCY_CODE.fullmatch(invoice.currency.strip()):
        issues.append(f"Currency is not a three-letter code: {invoice.currency}")
    return issues


def plausible_amounts(invoice: Invoice) -> list[str]:
    """Flag amounts no rule can do arithmetic on, so they are reported and not silently skipped."""
    amounts: list[tuple[str, float | None]] = [
        ("Subtotal", invoice.subtotal),
        ("Tax", invoice.tax),
        ("Total", invoice.total),
    ]
    for index, item in enumerate(invoice.line_items, start=1):
        amounts += [
            (f"Line {index} quantity", item.quantity),
            (f"Line {index} unit price", item.unit_price),
            (f"Line {index} amount", item.amount),
        ]
    return [
        f"{label} is not a usable number: {value}"
        for label, value in amounts
        if value is not None and not usable(value)
    ]


def dates(invoice: Invoice) -> list[str]:
    issues = []
    invoice_date, due_date = parse_date(invoice.invoice_date), parse_date(invoice.due_date)
    if invoice.invoice_date and invoice_date is None:
        issues.append(f"Invoice date is not a valid date: {invoice.invoice_date}")
    if invoice.due_date and due_date is None:
        issues.append(f"Due date is not a valid date: {invoice.due_date}")
    if invoice_date and due_date and due_date < invoice_date:
        issues.append("Due date is before the invoice date")
    return issues


def line_arithmetic(invoice: Invoice) -> list[str]:
    issues = []
    for index, item in enumerate(invoice.line_items, start=1):
        if item.quantity is None or item.unit_price is None or not (usable(item.quantity) and usable(item.unit_price)):
            continue
        expected = (Decimal(str(item.quantity)) * Decimal(str(item.unit_price))).quantize(CENT)
        amount = money(item.amount)
        if amount is not None and abs(expected - amount) > CENT:
            issues.append(f"Line {index}: quantity × unit price is {expected}, but the amount says {amount}")
    return issues


def line_items_match_totals(invoice: Invoice) -> list[str]:
    if not invoice.line_items:
        return ["No line items found"]
    lines = sum((money(item.amount) or Decimal("0") for item in invoice.line_items), Decimal("0"))
    subtotal, tax, total = money(invoice.subtotal), money(invoice.tax), money(invoice.total)
    if subtotal is not None:
        if abs(lines - subtotal) > CENT:
            return [f"Line items add up to {lines}, but the subtotal says {subtotal}"]
    elif total is not None:
        # No printed subtotal: the line items and any tax must still account for the total.
        expected = lines + (tax or Decimal("0"))
        if abs(expected - total) > CENT:
            what = "Line items plus tax add up to" if tax else "Line items add up to"
            return [f"{what} {expected}, but the total says {total}"]
    return []


def totals(invoice: Invoice) -> list[str]:
    subtotal, tax, total = money(invoice.subtotal), money(invoice.tax), money(invoice.total)
    issues = []
    if subtotal is not None and total is not None:
        expected = subtotal + (tax or Decimal("0"))
        if abs(expected - total) > CENT:
            issues.append(f"Subtotal plus tax is {expected}, but the total says {total}")
    if invoice.document_type == "invoice" and total is not None and total < 0:
        issues.append("Total is negative on a document marked as an invoice")
    return issues


def model_uncertainty(invoice: Invoice) -> list[str]:
    if invoice.uncertain_fields:
        return ["Model was unsure about: " + ", ".join(invoice.uncertain_fields)]
    return []


RULES: list[Rule] = [
    required_fields,
    dates,
    plausible_amounts,
    line_arithmetic,
    line_items_match_totals,
    totals,
    model_uncertainty,
]


def validate(invoice: Invoice, rules: list[Rule] | None = None) -> list[str]:
    """Run every rule. Documents that are not invoices are not validated."""
    if invoice.document_type == "other":
        return []
    return [issue for rule in (rules if rules is not None else RULES) for issue in rule(invoice)]
