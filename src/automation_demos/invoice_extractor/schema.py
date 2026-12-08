from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str
    quantity: float | None = Field(description="Null when the document shows no quantity.")
    unit_price: float | None = Field(description="Null when the document shows no unit price.")
    amount: float = Field(description="Line total exactly as printed.")


class Invoice(BaseModel):
    document_type: Literal["invoice", "credit_note", "other"] = Field(
        description="'other' for anything that is not a request for payment, such as a delivery note or quote."
    )
    vendor_name: str | None
    vendor_tax_id: str | None = Field(description="VAT, GST or tax registration number of the vendor.")
    invoice_number: str | None
    invoice_date: str | None = Field(description="ISO 8601 date, YYYY-MM-DD.")
    due_date: str | None = Field(description="ISO 8601 date, YYYY-MM-DD. Null if not stated.")
    po_number: str | None
    currency: str | None = Field(description="ISO 4217 code such as USD, EUR, GBP.")
    line_items: list[LineItem]
    subtotal: float | None
    tax: float | None
    total: float | None = Field(description="Amount due exactly as printed, even if it looks wrong.")
    uncertain_fields: list[str] = Field(
        description="Names of fields above that were illegible, ambiguous or inferred rather than read."
    )
    notes: str | None = Field(description="One short sentence on anything a reviewer should know, else null.")
