"""The invoice batch pipeline and its outputs, with the model replaced by a stub extractor."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import SAMPLES, make_invoice
from openpyxl import load_workbook

from automation_demos.common import llm
from automation_demos.invoice_extractor import export, pipeline


def write(folder: Path, *names: str) -> list[Path]:
    for name in names:
        (folder / name).write_bytes(b"x")
    return pipeline.find_documents(folder)


def test_find_documents_keeps_supported_files_in_name_order(tmp_path):
    (tmp_path / "sub").mkdir()
    found = write(tmp_path, "b.PDF", "a.txt", "notes.docx", "scan.jpeg", "photo.png")
    assert [p.name for p in found] == ["a.txt", "b.PDF", "photo.png", "scan.jpeg"]


@pytest.mark.parametrize(
    ("name", "block_type", "media_type"),
    [("x.pdf", "document", "application/pdf"), ("x.png", "image", "image/png"), ("x.JPG", "image", "image/jpeg")],
)
def test_binary_files_are_attached_with_the_right_media_type(tmp_path, name, block_type, media_type):
    (tmp_path / name).write_bytes(b"\x00\x01binary")
    attachment, prompt = pipeline.build_content(tmp_path / name)
    assert attachment["type"] == block_type
    assert attachment["source"] == {"type": "base64", "media_type": media_type, "data": "AAFiaW5hcnk="}
    assert prompt["type"] == "text"


def test_text_files_are_sent_inline_and_wrapped_as_data(tmp_path):
    (tmp_path / "x.txt").write_text("Total: $5")
    document, _ = pipeline.build_content(tmp_path / "x.txt")
    assert document == {"type": "text", "text": "<document>\nTotal: $5\n</document>"}


def test_status_and_review_reasons():
    assert pipeline.Result("a.pdf", make_invoice()).status == "ok"
    assert pipeline.Result("a.pdf", make_invoice()).review_reasons == []
    flagged = pipeline.Result("a.pdf", make_invoice(), issues=["Missing total"])
    assert (flagged.status, flagged.review_reasons) == ("needs review", ["Missing total"])
    failed = pipeline.Result("a.pdf", error="rate limited after retries")
    assert (failed.status, failed.review_reasons) == ("failed", ["rate limited after retries"])
    note = pipeline.Result("a.pdf", make_invoice(document_type="other", notes="Delivery note"))
    assert (note.status, note.review_reasons) == ("skipped", ["Not an invoice: Delivery note"])
    assert pipeline.Result("a.pdf", make_invoice(document_type="other")).review_reasons == ["Not an invoice"]


def run(tmp_path: Path, by_name: dict[str, object]) -> list[pipeline.Result]:
    """Process one stub file per entry; a value that is an exception is raised by the extractor."""

    def extract(path: Path):
        value = by_name[path.name]
        if isinstance(value, Exception):
            raise value
        return value

    return pipeline.process(write(tmp_path, *by_name), extract)


def test_duplicates_are_flagged_on_the_second_file_seen(tmp_path):
    results = run(
        tmp_path,
        {
            "a.pdf": make_invoice(),
            "b.pdf": make_invoice(vendor_name=" harbour office supplies ", invoice_number="inv-2041"),
            "c.pdf": make_invoice(invoice_number="INV-2042"),
            "d.pdf": make_invoice(document_type="other"),
            "e.pdf": llm.LLMError("failed"),
        },
    )
    assert [r.issues for r in results] == [[], ["Duplicate of a.pdf (same vendor and invoice number)"], [], [], []]


@pytest.mark.parametrize("number", ["INV 2041", "inv2041", "INV\u200b-2041", "INV_2041", "#INV-2041"])
def test_duplicates_are_matched_despite_spacing_and_punctuation(tmp_path, number):
    results = run(tmp_path, {"a.pdf": make_invoice(), "b.pdf": make_invoice(invoice_number=number)})
    assert results[1].issues == ["Duplicate of a.pdf (same vendor and invoice number)"]


def test_same_number_from_another_vendor_is_not_a_duplicate(tmp_path):
    results = run(tmp_path, {"a.pdf": make_invoice(), "b.pdf": make_invoice(vendor_name="Kestrel Cloud")})
    assert [r.issues for r in results] == [[], []]


def test_an_unreadable_file_is_a_recorded_failure_and_the_batch_continues(tmp_path):
    results = run(tmp_path, {"a.pdf": PermissionError(13, "Permission denied"), "b.pdf": make_invoice()})
    assert [(r.status, r.error) for r in results] == [
        ("failed", "could not read the file: Permission denied"),
        ("ok", None),
    ]


def test_one_failed_document_does_not_stop_the_batch(tmp_path):
    documents = write(tmp_path, "1.pdf", "2.pdf", "3.pdf")
    progress = []

    def extract(path: Path):
        if path.name == "2.pdf":
            raise llm.LLMError("rate limited after retries", retryable=True)
        return make_invoice(invoice_number=path.stem)

    results = pipeline.process(documents, extract, on_progress=progress.append)
    assert [r.status for r in results] == ["ok", "failed", "ok"]
    assert results[1].error == "rate limited after retries"
    assert progress == results


def test_duplicate_status_is_final_when_progress_is_reported(tmp_path):
    statuses = []
    documents = write(tmp_path, "1.pdf", "2.pdf")
    pipeline.process(documents, lambda path: make_invoice(), on_progress=lambda r: statuses.append(r.status))
    assert statuses == ["ok", "needs review"]


def test_oversized_files_are_rejected_without_calling_the_model(tmp_path, monkeypatch):
    documents = write(tmp_path, "big.pdf")
    monkeypatch.setattr(pipeline, "MAX_BYTES", 0)

    def extract(path: Path):
        raise AssertionError("the model must not be called")

    assert pipeline.process(documents, extract)[0].error == "file is larger than 20 MB"


def test_validation_issues_reach_the_result(tmp_path):
    documents = write(tmp_path, "1.pdf")
    result = pipeline.process(documents, lambda path: make_invoice(total=1400.00))[0]
    assert result.status == "needs review" and "Subtotal plus tax" in result.issues[0]


def test_unexpected_errors_are_not_swallowed(tmp_path):
    def extract(path: Path):
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        pipeline.process(write(tmp_path, "1.pdf"), extract)


def test_sample_folder_contains_the_documented_cases():
    names = [p.name for p in pipeline.find_documents(SAMPLES / "invoices")]
    assert len(names) == 6 and "freelancer-email-invoice.txt" in names


def results_for_export() -> list[pipeline.Result]:
    return [
        pipeline.Result("clean.pdf", make_invoice()),
        pipeline.Result(
            "wrong.pdf",
            make_invoice(invoice_number="BL-7730", vendor_name="<b>Brightline</b>"),
            issues=["Total is wrong"],
        ),
        pipeline.Result("note.pdf", make_invoice(document_type="other", line_items=[], notes="Delivery note")),
        pipeline.Result("broken.pdf", error="response was cut off at the output limit"),
    ]


def test_spreadsheet_has_invoices_lines_and_a_review_tab(tmp_path):
    export.write_xlsx(results_for_export(), tmp_path / "out.xlsx")
    workbook = load_workbook(tmp_path / "out.xlsx")
    assert workbook.sheetnames == ["Invoices", "Line items", "Needs review"]

    invoices = list(workbook["Invoices"].iter_rows(values_only=True))
    assert invoices[0] == tuple(export.INVOICE_COLUMNS)
    assert [row[0] for row in invoices[1:]] == ["clean.pdf", "wrong.pdf"]  # non-invoices and failures are excluded
    assert invoices[1][12] == 1346.49 and isinstance(invoices[1][12], float)  # totals stay numeric

    assert workbook["Line items"].max_row == 1 + 6
    review = list(workbook["Needs review"].iter_rows(min_row=2, values_only=True))
    assert review == [
        ("wrong.pdf", "needs review", "Total is wrong"),
        ("note.pdf", "skipped", "Not an invoice: Delivery note"),
        ("broken.pdf", "failed", "response was cut off at the output limit"),
    ]


@pytest.mark.parametrize("hostile", ['=HYPERLINK("http://evil.example","Pay here")', "=1+1", "+SUM(A1:A9)", "@cmd"])
def test_text_from_a_document_is_never_stored_as_a_formula(tmp_path, hostile):
    results = [pipeline.Result(hostile + ".pdf", make_invoice(vendor_name=hostile, notes=hostile))]
    export.write_xlsx(results, tmp_path / "out.xlsx")

    workbook = load_workbook(tmp_path / "out.xlsx")
    cells = [cell for sheet in workbook for row in sheet.iter_rows() for cell in row]
    assert not [cell.coordinate for cell in cells if cell.data_type == "f"]
    assert sum(cell.value == hostile for cell in cells) == 2  # vendor and notes, kept as readable text


def test_control_characters_in_extracted_text_do_not_break_the_spreadsheet(tmp_path):
    results = [pipeline.Result("a.pdf", make_invoice(notes="page one\x0cpage two\x00"))]
    export.write_xlsx(results, tmp_path / "out.xlsx")
    assert load_workbook(tmp_path / "out.xlsx")["Invoices"]["N2"].value == "page one page two "


def test_spreadsheet_is_valid_when_nothing_was_extracted(tmp_path):
    export.write_xlsx([pipeline.Result("broken.pdf", error="x")], tmp_path / "out.xlsx")
    assert load_workbook(tmp_path / "out.xlsx")["Invoices"].max_row == 1


def test_html_report_counts_statuses_and_escapes_document_content(tmp_path):
    export.write_html(results_for_export(), tmp_path / "report.html", "4 model calls")
    report = (tmp_path / "report.html").read_text()
    assert "Review queue" in report and "4 model calls" in report
    assert "&lt;b&gt;Brightline&lt;/b&gt;" in report and "<b>Brightline</b>" not in report
    assert "USD 1,346.49" in report


def test_html_report_omits_the_review_queue_when_everything_is_clean(tmp_path):
    export.write_html([pipeline.Result("clean.pdf", make_invoice())], tmp_path / "report.html", "")
    assert "Review queue" not in (tmp_path / "report.html").read_text()
