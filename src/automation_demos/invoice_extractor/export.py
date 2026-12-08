"""Write the results as a spreadsheet for the finance team and an HTML summary."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from automation_demos.common import html

from .pipeline import Result

INVOICE_COLUMNS = [
    "File",
    "Status",
    "Type",
    "Vendor",
    "Vendor tax ID",
    "Invoice number",
    "Invoice date",
    "Due date",
    "PO number",
    "Currency",
    "Subtotal",
    "Tax",
    "Total",
    "Notes",
]


# Control characters that the spreadsheet format cannot store. Form feeds are common in PDF text.
UNSTORABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _sheet(workbook: Workbook, title: str, headers: list[str], rows: list[list[Any]]) -> None:
    sheet = workbook.create_sheet(title)
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append([UNSTORABLE.sub(" ", value) if isinstance(value, str) else value for value in row])
        for cell in sheet[sheet.max_row]:
            # Text from a document must never run as a formula. openpyxl treats any string
            # starting with "=" as one, so store it as plain text instead.
            if cell.data_type == "f":
                cell.data_type = "s"
    sheet.freeze_panes = "A2"
    for index, header in enumerate(headers, start=1):
        longest = max([len(str(header))] + [len(str(r[index - 1])) for r in rows if r[index - 1] is not None])
        sheet.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 10), 60)


def write_xlsx(results: list[Result], path: Path) -> None:
    invoices: list[list[Any]] = []
    lines: list[list[Any]] = []
    review: list[list[Any]] = []
    for result in results:
        inv = result.invoice
        if inv and inv.document_type != "other":
            invoices.append(
                [
                    result.file,
                    result.status,
                    inv.document_type,
                    inv.vendor_name,
                    inv.vendor_tax_id,
                    inv.invoice_number,
                    inv.invoice_date,
                    inv.due_date,
                    inv.po_number,
                    inv.currency,
                    inv.subtotal,
                    inv.tax,
                    inv.total,
                    inv.notes,
                ]
            )
            for number, item in enumerate(inv.line_items, start=1):
                lines.append(
                    [
                        result.file,
                        inv.invoice_number,
                        number,
                        item.description,
                        item.quantity,
                        item.unit_price,
                        item.amount,
                    ]
                )
        for reason in result.review_reasons:
            review.append([result.file, result.status, reason])

    workbook = Workbook()
    del workbook["Sheet"]  # drop the default empty sheet
    _sheet(workbook, "Invoices", INVOICE_COLUMNS, invoices)
    _sheet(
        workbook,
        "Line items",
        ["File", "Invoice number", "Line", "Description", "Quantity", "Unit price", "Amount"],
        lines,
    )
    _sheet(workbook, "Needs review", ["File", "Status", "Reason"], review)
    workbook.save(path)


STATUS_KIND = {"ok": "ok", "needs review": "warn", "failed": "bad", "skipped": "muted"}


def _amount(value: float | None, currency: str | None) -> str:
    return "" if value is None else escape(f"{currency or ''} {value:,.2f}".strip())


def write_html(results: list[Result], path: Path, usage_summary: str) -> None:
    counts = {status: sum(r.status == status for r in results) for status in STATUS_KIND}
    body = html.stats(
        [
            ("Documents", str(len(results))),
            ("Ready to post", str(counts["ok"])),
            ("Need review", str(counts["needs review"])),
            ("Not invoices", str(counts["skipped"])),
            ("Failed", str(counts["failed"])),
        ]
    )

    rows = []
    for r in results:
        inv = r.invoice
        rows.append(
            [
                escape(r.file),
                html.tag(r.status, STATUS_KIND[r.status]),
                escape((inv.vendor_name or "") if inv else ""),
                html.nowrap((inv.invoice_number or "") if inv else ""),
                html.nowrap((inv.invoice_date or "") if inv else ""),
                str(len(inv.line_items)) if inv else "",
                _amount(inv.total, inv.currency) if inv else "",
            ]
        )
    body += "<h2>All documents</h2>" + html.table(
        ["File", "Status", "Vendor", "Invoice no.", "Date", "Lines", "Total"], rows, numeric={5, 6}
    )

    flagged = [r for r in results if r.status != "ok"]
    if flagged:
        body += "<h2>Review queue</h2>"
        for r in flagged:
            items = "".join(f"<li>{escape(reason)}</li>" for reason in r.review_reasons)
            body += f'<div class="card"><b>{escape(r.file)}</b> {html.tag(r.status, STATUS_KIND[r.status])}<ul>{items}</ul></div>'

    path.write_text(
        html.page(
            "Invoice extraction run",
            "Fields read by Claude, then checked by deterministic rules before anything reaches the ledger.",
            body,
            usage_summary,
        ),
        encoding="utf-8",
    )
