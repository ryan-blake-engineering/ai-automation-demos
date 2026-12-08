"""Generate the sample invoice PDFs. All companies, people and numbers are invented."""

from __future__ import annotations

import shutil
from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parent.parent / "samples" / "invoices"


def money(value: float) -> str:
    return f"{value:,.2f}"


def build(
    filename,
    *,
    title,
    vendor,
    vendor_lines,
    customer_lines,
    meta,
    items,
    currency,
    tax_label=None,
    tax_rate=0.0,
    printed_total=None,
    footer="",
    show_prices=True,
    boxed=False,
):
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, 18)
    pdf.add_page()

    if boxed:
        pdf.set_fill_color(32, 52, 92)
        pdf.rect(0, 0, 210, 32, style="F")
        pdf.set_text_color(255, 255, 255)
        pdf.set_xy(15, 10)
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 10, vendor)
        pdf.set_text_color(0, 0, 0)
        pdf.set_xy(15, 40)
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("Helvetica", "B", 22)
        pdf.cell(100, 10, title)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 10, vendor, align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9)
    top = pdf.get_y() + 2
    pdf.set_xy(15, top)
    pdf.multi_cell(85, 4.5, "\n".join(vendor_lines))
    left_bottom = pdf.get_y()
    pdf.set_xy(120, top)
    pdf.multi_cell(75, 4.5, "\n".join(f"{k}: {v}" for k, v in meta), align="R")
    pdf.set_y(max(left_bottom, pdf.get_y()) + 6)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 5, "Bill to" if show_prices else "Deliver to", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(90, 4.5, "\n".join(customer_lines))
    pdf.ln(6)

    widths = [100, 20, 30, 30] if show_prices else [150, 30]
    headers = ["Description", "Qty", "Unit price", "Amount"] if show_prices else ["Description", "Qty"]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(235, 238, 243)
    for width, header in zip(widths, headers, strict=False):
        pdf.cell(width, 7, header, border="B", fill=True, align="L" if header == "Description" else "R")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    subtotal = 0.0
    for description, qty, unit in items:
        amount = round(qty * unit, 2)
        subtotal += amount
        pdf.cell(widths[0], 7, description, border="B")
        pdf.cell(widths[1], 7, f"{qty:g}", border="B", align="R")
        if show_prices:
            pdf.cell(widths[2], 7, money(unit), border="B", align="R")
            pdf.cell(widths[3], 7, money(amount), border="B", align="R")
        pdf.ln()

    if show_prices:
        tax = round(subtotal * tax_rate, 2)
        total = printed_total if printed_total is not None else round(subtotal + tax, 2)
        pdf.ln(3)
        rows = [("Subtotal", money(subtotal))]
        if tax_label:
            rows.append((tax_label, money(tax)))
        rows.append((f"Total due ({currency})", money(total)))
        for index, (label, value) in enumerate(rows):
            pdf.set_font("Helvetica", "B" if index == len(rows) - 1 else "", 10 if index == len(rows) - 1 else 9)
            pdf.cell(150, 6, label, align="R")
            pdf.cell(30, 6, value, align="R", new_x="LMARGIN", new_y="NEXT")

    if footer:
        pdf.ln(10)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(90, 90, 90)
        pdf.multi_cell(0, 4, footer)
    pdf.output(str(OUT / filename))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    customer = ["Meridian Dental Group", "Accounts Payable", "400 Alder Street", "Portland, OR 97204"]

    build(
        "harbour-office-supplies-INV-2041.pdf",
        title="INVOICE",
        vendor="Harbour Office Supplies",
        vendor_lines=["18 Quay Road", "Seattle, WA 98101", "Tax ID: 91-5550142", "billing@harbour-office.example"],
        customer_lines=customer,
        meta=[
            ("Invoice no.", "INV-2041"),
            ("Invoice date", "3 November 2026"),
            ("Due date", "3 December 2026"),
            ("PO number", "PO-88213"),
        ],
        items=[
            ("Copy paper A4, case of 10 reams", 6, 42.50),
            ("Toner cartridge, black, high yield", 4, 89.00),
            ("Ergonomic desk chair", 2, 315.00),
        ],
        currency="USD",
        tax_label="Sales tax (8.5%)",
        tax_rate=0.085,
        footer="Payment terms: net 30. Please quote the invoice number with your payment.",
    )
    shutil.copy(OUT / "harbour-office-supplies-INV-2041.pdf", OUT / "harbour-office-supplies-INV-2041-resend.pdf")

    build(
        "kestrel-cloud-2026-118.pdf",
        title="Tax invoice",
        vendor="Kestrel Cloud Hosting B.V.",
        boxed=True,
        vendor_lines=["Prinsengracht 501", "1016 HR Amsterdam, Netherlands", "VAT: NL855501234B01"],
        customer_lines=["Meridian Dental Group", "400 Alder Street", "Portland, OR 97204, USA"],
        meta=[("Number", "2026-118"), ("Date", "2026-11-15"), ("Payment due", "2026-11-29")],
        items=[
            ("Managed Kubernetes cluster, November 2026", 1, 1480.00),
            ("Object storage, 2.4 TB", 2.4, 21.00),
            ("Priority support plan", 1, 250.00),
        ],
        currency="EUR",
        tax_label="VAT 21%",
        tax_rate=0.21,
        footer="IBAN NL00 KEST 0000 5550 14. Late payments are subject to statutory interest.",
    )

    build(
        "brightline-logistics-BL-7730.pdf",
        title="INVOICE",
        vendor="Brightline Logistics Ltd",
        vendor_lines=["Unit 7, Canal Wharf", "Leeds LS11 5PS, United Kingdom", "VAT reg: GB 555 0142 77"],
        customer_lines=["Meridian Dental Group (UK) Ltd", "22 Park Row", "Leeds LS1 5JF"],
        meta=[("Invoice", "BL-7730"), ("Date", "21/11/2026"), ("Due", "21/12/2026"), ("Your ref", "MDG-UK-0457")],
        items=[
            ("Pallet delivery, Leeds to Manchester", 3, 64.00),
            ("Tail-lift surcharge", 3, 12.50),
            ("Storage, 14 days", 14, 4.75),
            ("Customs paperwork", 1, 45.00),
        ],
        currency="GBP",
        tax_label="VAT @ 20%",
        tax_rate=0.20,
        printed_total=438.60,  # deliberately wrong: the correct total is 409.20
        footer="Bank: sort code 00-00-00, account 55501427.",
    )

    build(
        "brightline-delivery-note-DN-5512.pdf",
        title="DELIVERY NOTE",
        vendor="Brightline Logistics Ltd",
        vendor_lines=["Unit 7, Canal Wharf", "Leeds LS11 5PS, United Kingdom"],
        customer_lines=["Meridian Dental Group (UK) Ltd", "Goods In, 22 Park Row", "Leeds LS1 5JF"],
        meta=[("Delivery note", "DN-5512"), ("Dispatched", "19/11/2026"), ("Your ref", "MDG-UK-0457")],
        items=[("Dental chair, boxed", 2, 0), ("Compressor unit", 1, 0), ("Consumables carton", 6, 0)],
        currency="GBP",
        show_prices=False,
        footer="This is not an invoice. Please check goods on receipt and report damage within 48 hours.",
    )

    (OUT / "freelancer-email-invoice.txt").write_text(
        "From: Dana Whitlock <dana@whitlock-design.example>\n"
        "Subject: Invoice for the November brochure work\n\n"
        "Hi team,\n\n"
        "Here's my invoice for November, dated 28 Nov 2026.\n\n"
        "  Brochure redesign, 12 hours at $85/hr ......... $1,020.00\n"
        "  Stock photo licences (3) ........................ $147.00\n"
        "  Print proofing visit ............................. $60.00\n\n"
        "  Total: $1,227.00\n\n"
        "Bank details are the same as last time. Thanks!\n\n"
        "Dana Whitlock\nWhitlock Design\n",
        encoding="utf-8",
    )
    print(f"Wrote samples to {OUT}")


if __name__ == "__main__":
    main()
