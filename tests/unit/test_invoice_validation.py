"""Each validation rule, in isolation."""

from __future__ import annotations

from decimal import Decimal

import pytest
from helpers import make_invoice

from automation_demos.invoice_extractor import validation
from automation_demos.invoice_extractor.schema import LineItem


def test_clean_invoice_passes_every_rule():
    assert validation.validate(make_invoice()) == []


@pytest.mark.parametrize("field", validation.REQUIRED_FIELDS)
def test_each_required_field_is_reported_when_missing(field):
    issues = validation.required_fields(make_invoice(**{field: None}))
    assert issues == [f"Missing {field.replace('_', ' ')}"]


def test_empty_string_counts_as_missing():
    assert validation.required_fields(make_invoice(invoice_number="")) == ["Missing invoice number"]


@pytest.mark.parametrize(
    ("invoice_date", "due_date", "expected"),
    [
        ("2026-11-03", "2026-12-03", []),
        ("2026-11-03", None, []),
        ("2026-12-10", "2026-12-03", ["Due date is before the invoice date"]),
        ("03/11/2026", "2026-12-03", ["Invoice date is not a valid date: 03/11/2026"]),
        ("2026-11-03", "soon", ["Due date is not a valid date: soon"]),
        ("2026-02-30", None, ["Invoice date is not a valid date: 2026-02-30"]),
    ],
)
def test_dates(invoice_date, due_date, expected):
    assert validation.dates(make_invoice(invoice_date=invoice_date, due_date=due_date)) == expected


def test_line_arithmetic_flags_the_wrong_line_only():
    items = [
        LineItem(description="Pallets", quantity=3, unit_price=64.00, amount=192.00),
        LineItem(description="Storage", quantity=14, unit_price=4.75, amount=70.00),
    ]
    issues = validation.line_arithmetic(make_invoice(line_items=items))
    assert issues == ["Line 2: quantity × unit price is 66.50, but the amount says 70.00"]


def test_line_arithmetic_skips_lines_without_quantity_or_price():
    items = [LineItem(description="Flat fee", quantity=None, unit_price=None, amount=60.00)]
    assert validation.line_arithmetic(make_invoice(line_items=items)) == []


def test_line_items_are_compared_with_the_subtotal():
    issues = validation.line_items_match_totals(make_invoice(subtotal=1300.00))
    assert issues == ["Line items add up to 1241.00, but the subtotal says 1300.00"]


def test_line_items_are_compared_with_the_total_when_there_is_no_subtotal_or_tax():
    invoice = make_invoice(subtotal=None, tax=None, total=1227.00)
    assert validation.line_items_match_totals(invoice) == ["Line items add up to 1241.00, but the total says 1227.00"]


def test_line_items_plus_tax_must_account_for_the_total_when_no_subtotal_is_printed():
    wrong = make_invoice(subtotal=None, tax=20.00, total=5000.00)
    assert validation.validate(wrong) == ["Line items plus tax add up to 1261.00, but the total says 5000.00"]
    assert validation.validate(make_invoice(subtotal=None, tax=105.49)) == []
    assert validation.validate(make_invoice(subtotal=None, tax=0, total=1241.00)) == []


def test_missing_line_items_are_reported():
    assert validation.line_items_match_totals(make_invoice(line_items=[])) == ["No line items found"]


def test_wrong_total_is_flagged():
    assert validation.totals(make_invoice(total=1400.00)) == [
        "Subtotal plus tax is 1346.49, but the total says 1400.00"
    ]


def test_total_without_tax_must_equal_subtotal():
    assert validation.totals(make_invoice(tax=None, total=1241.00)) == []


def test_negative_total_is_flagged_on_invoices_but_not_credit_notes():
    negative = {"subtotal": -100.00, "tax": 0, "total": -100.00}
    assert validation.totals(make_invoice(**negative)) == ["Total is negative on a document marked as an invoice"]
    assert validation.totals(make_invoice(document_type="credit_note", **negative)) == []


def test_one_cent_rounding_differences_are_tolerated():
    assert validation.totals(make_invoice(total=1346.50)) == []
    assert validation.totals(make_invoice(total=1346.51)) != []


def test_binary_float_noise_does_not_cause_false_alarms():
    items = [
        LineItem(description="Storage", quantity=2.4, unit_price=21.00, amount=50.40),
        LineItem(description="Support", quantity=3, unit_price=0.1, amount=0.3),
    ]
    assert validation.validate(make_invoice(line_items=items, subtotal=50.70, tax=10.65, total=61.35)) == []


def test_fields_the_model_was_unsure_about_are_surfaced():
    issues = validation.model_uncertainty(make_invoice(uncertain_fields=["vendor_tax_id", "due_date"]))
    assert issues == ["Model was unsure about: vendor_tax_id, due_date"]


def test_non_invoices_are_not_validated():
    assert (
        validation.validate(make_invoice(document_type="other", invoice_number=None, total=None, line_items=[])) == []
    )


def test_validate_accepts_a_custom_rule_list():
    def always_complain(invoice):
        return ["custom rule fired"]

    assert validation.validate(make_invoice(), rules=[always_complain]) == ["custom rule fired"]
    assert validation.validate(make_invoice(), rules=[]) == []


def test_money_and_date_helpers():
    assert validation.money(None) is None
    assert validation.money(0.1 + 0.2) == Decimal("0.30")
    assert validation.parse_date(None) is None and validation.parse_date("") is None


@pytest.mark.parametrize("value", ["20261103", "2026-W49-1", "2026-11-03T10:00:00", "03/11/2026", "2026-02-30"])
def test_only_plain_calendar_dates_are_accepted(value):
    assert validation.dates(make_invoice(invoice_date=value, due_date=None)) == [
        f"Invoice date is not a valid date: {value}"
    ]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 1e30, -1e30])
def test_unusable_amounts_are_reported_and_never_crash_the_rules(value):
    issues = validation.validate(make_invoice(total=value))
    assert f"Total is not a usable number: {value}" in issues

    line = LineItem(description="Paper", quantity=value, unit_price=2.0, amount=value)
    issues = validation.validate(make_invoice(line_items=[line]))
    assert f"Line 1 quantity is not a usable number: {value}" in issues
    assert f"Line 1 amount is not a usable number: {value}" in issues


def test_whitespace_only_fields_count_as_missing():
    assert validation.required_fields(make_invoice(vendor_name="   ")) == ["Missing vendor name"]


@pytest.mark.parametrize(("currency", "flagged"), [("USD", False), ("eur", False), ("$", True), ("US Dollars", True)])
def test_currency_must_be_a_three_letter_code(currency, flagged):
    issues = validation.required_fields(make_invoice(currency=currency))
    assert issues == ([f"Currency is not a three-letter code: {currency}"] if flagged else [])
