"""Knowledge-base assistant: document loading and citation rendering."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from helpers import SAMPLES

from automation_demos.kb_assistant import assistant, cli


def text(body: str, *citations) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=body, citations=list(citations) or None)


def cite(title: str | None, quote: str, index: int = 0) -> SimpleNamespace:
    return SimpleNamespace(document_title=title, document_index=index, cited_text=quote)


def test_citations_become_numbered_markers_with_a_source_list():
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            text("Yes, within 30 days", cite("returns-policy.md", "within 30 days of delivery")),
            text(
                ". The customer pays postage.\n",
                cite("returns-policy.md", " The customer pays return postage "),
                cite("returns-policy.md", "within 30 days of delivery"),
            ),
            text("Anything else?"),
        ]
    )
    answer = assistant.render("Can they return it?", response)
    assert answer.text == "Yes, within 30 days [1]. The customer pays postage. [2][1]\nAnything else?"
    assert [(s.number, s.document, s.quote) for s in answer.sources] == [
        (1, "returns-policy.md", "within 30 days of delivery"),
        (2, "returns-policy.md", "The customer pays return postage"),
    ]
    assert answer.grounded and answer.question == "Can they return it?"


def test_quotes_are_tidied_for_display():
    assert assistant.clean_quote("## Standard returns\n\nCustomers may return\n unused items. ") == (
        "Customers may return unused items."
    )
    assert assistant.clean_quote("# Only a heading") == ""


def test_a_passage_cited_twice_in_one_block_gets_one_marker():
    quote = cite("warranty.md", "5-year warranty")
    assert assistant.render("q", SimpleNamespace(content=[text("Covered.", quote, quote)])).text == "Covered. [1]"


def test_untitled_documents_are_labelled_by_position():
    answer = assistant.render("q", SimpleNamespace(content=[text("Yes.", cite(None, "quote", index=2))]))
    assert answer.sources[0].document == "document 3"


def test_answer_without_citations_is_unverified():
    answer = assistant.render("q", SimpleNamespace(content=[text("Refunds take a week.")]))
    assert (answer.label, answer.grounded, answer.sources) == ("no source found", False, [])


@pytest.mark.parametrize(
    ("status", "cited", "label"),
    [
        ("Status: answered", True, "sourced"),
        ("Status: partly answered", True, "partly covered"),
        ("Status: not in documents", False, "not in the documents"),
        ("Status: not in documents", True, "not in the documents"),  # a related quote does not make it an answer
        ("Status: answered", False, "no source found"),  # a claim with no quote is not trusted
        ("status:  ANSWERED", True, "sourced"),
    ],
)
def test_status_line_sets_the_label_and_is_removed_from_the_text(status, cited, label):
    citations = [cite("returns-policy.md", "within 30 days")] if cited else []
    response = SimpleNamespace(content=[text(f"{status}\n\nThe answer.", *citations)])
    answer = assistant.render("q", response)
    assert answer.label == label
    assert answer.text.startswith("The answer.") and "Status" not in answer.text
    assert answer.grounded is (label in {"sourced", "partly covered"})


@pytest.mark.parametrize(
    "first_line",
    [
        "**Status: not in documents**",
        "Status: not in documents.",
        "__Status:__ Not In Documents",
        "  status: not in documents  ",
    ],
)
def test_status_line_is_read_despite_emphasis_marks_or_a_full_stop(first_line):
    answer = assistant.render("q", SimpleNamespace(content=[text(f"{first_line}\n\nAsk the finance team.")]))
    assert (answer.label, answer.text) == ("not in the documents", "Ask the finance team.")


def test_quote_cleaning_removes_headings_but_keeps_lines_that_merely_start_with_a_hash():
    assert assistant.clean_quote("## Refund rules\n#1 rule: 30 days\n#hashtag") == "#1 rule: 30 days #hashtag"


def test_status_is_only_read_from_the_start_of_the_reply():
    response = SimpleNamespace(content=[text("See below."), text("\nStatus: not in documents\n")])
    answer = assistant.render("q", response)
    assert answer.coverage is None and "Status: not in documents" in answer.text


def test_failed_answers_are_labelled_failed():
    assert assistant.Answer("q", error="network error reaching the API").label == "failed"


def test_sample_documents_load_with_citations_on_and_one_cache_breakpoint():
    blocks = assistant.load_documents(SAMPLES / "kb")
    assert [b["title"] for b in blocks] == [
        "returns-policy.md",
        "shipping-policy.md",
        "support-playbook.md",
        "warranty.md",
    ]
    assert all(b["citations"] == {"enabled": True} and b["source"]["media_type"] == "text/plain" for b in blocks)
    assert ["cache_control" in b for b in blocks] == [False, False, False, True]


def test_questions_file_is_not_loaded_as_a_document(tmp_path):
    (tmp_path / "policy.md").write_text("Refunds take 5 days.")
    (tmp_path / "questions.txt").write_text("How long?")
    assert [b["title"] for b in assistant.load_documents(tmp_path)] == ["policy.md"]


def test_empty_folder_is_an_error(tmp_path):
    with pytest.raises(ValueError, match=r"No \.md or \.txt documents"):
        assistant.load_documents(tmp_path)


def test_document_sets_too_large_to_load_whole_are_refused(tmp_path, monkeypatch):
    (tmp_path / "big.md").write_text("x" * 50)
    monkeypatch.setattr(assistant, "MAX_TOTAL_CHARS", 10)
    with pytest.raises(ValueError, match="retrieval"):
        assistant.load_documents(tmp_path)


def test_html_report_shows_sources_and_flags_unsourced_answers(tmp_path):
    answers = [
        assistant.Answer(
            "Refund time?", "5 working days [1]", [assistant.Source(1, "returns-policy.md", "within 5 working days")]
        ),
        assistant.Answer("Price match?", "The documents do not cover <price matching>.", coverage="none"),
        assistant.Answer("Refund?", "About a week."),
        assistant.Answer("Broken?", error="network error reaching the API"),
    ]
    cli.write_html(answers, tmp_path / "report.html", "3 model calls")
    report = (tmp_path / "report.html").read_text()
    assert all(label in report for label in ("sourced", "not in the documents", "no source found", "failed"))
    assert "“within 5 working days”" in report and "&lt;price matching&gt;" in report
