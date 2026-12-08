"""Deterministic checks on extracted invoices.

Each rule is a small function that takes an Invoice and returns a list of
human-readable problems. Anything a rule returns sends the invoice to a person.
To add a check, write a function with the same signature and append it to RULES.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from .schema import Invoice

Rule = Callable[[Invoice], list[str]]

CENT = Decimal("0.01")
REQUIRED_FIELDS = ("vendor_name", "invoice_number", "invoice_date", "currency", "total")


def money(value: float | None) -> Decimal | None:
    """Convert a model-supplied float to an exact two-decimal amount."""
    return None if value is None else Decimal(str(value)).quantize(CENT)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def required_fields(invoice: Invoice) -> list[str]:
    return [f"Missing {name.replace('_', ' ')}" for name in REQUIRED_FIELDS if getattr(invoice, name) in (None, "")]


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
        if item.quantity is None or item.unit_price is None:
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
    subtotal, total = money(invoice.subtotal), money(invoice.total)
    if subtotal is not None:
        label, target = "subtotal", subtotal
    elif total is not None and invoice.tax is None:
        label, target = "total", total
    else:
        return []
    if abs(lines - target) > CENT:
        return [f"Line items add up to {lines}, but the {label} says {target}"]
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


RULES: list[Rule] = [required_fields, dates, line_arithmetic, line_items_match_totals, totals, model_uncertainty]


def validate(invoice: Invoice, rules: list[Rule] | None = None) -> list[str]:
    """Run every rule. Documents that are not invoices are not validated."""
    if invoice.document_type == "other":
        return []
    return [issue for rule in (rules if rules is not None else RULES) for issue in rule(invoice)]
