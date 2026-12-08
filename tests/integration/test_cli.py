"""Each command-line tool end to end, with only the HTTP layer faked."""

from __future__ import annotations

import csv
import json
import shutil

import httpx2
import pytest
from helpers import SAMPLES, error_body, fake_client, json_of, make_invoice, make_triage, message_body
from openpyxl import load_workbook

from automation_demos.common import llm
from automation_demos.inbox_triage import cli as inbox_cli
from automation_demos.invoice_extractor import cli as invoice_cli
from automation_demos.kb_assistant import cli as kb_cli


@pytest.fixture
def serve(monkeypatch):
    """Route the CLI's API client to a handler function and record the requests it receives."""

    def install(handler):
        requests: list[dict] = []

        def recording(request: httpx2.Request) -> httpx2.Response:
            requests.append(json_of(request))
            return handler(requests[-1])

        monkeypatch.setattr(llm, "make_client", lambda: fake_client(recording))
        return requests

    return install


# --- invoice extractor ---------------------------------------------------------------


def test_invoice_cli_writes_a_spreadsheet_and_report_for_the_sample_folder(serve, tmp_path, capsys):
    def handler(body: dict) -> httpx2.Response:
        if body["messages"][0]["content"][0]["type"] == "text":  # the emailed text invoice
            return httpx2.Response(429, json=error_body("rate_limit_error", "slow down"))
        return httpx2.Response(200, json=message_body(make_invoice().model_dump_json()))

    requests = serve(handler)
    assert invoice_cli.main([str(SAMPLES / "invoices"), "--out", str(tmp_path)]) == 0

    assert len(requests) == 6
    out = capsys.readouterr().out
    assert "Processing 6 documents" in out and "1 ready, 5 for review" in out
    assert "freelancer-email-invoice.txt: rate limited after retries" in out

    review = list(load_workbook(tmp_path / "invoices.xlsx")["Needs review"].iter_rows(min_row=2, values_only=True))
    assert sum("Duplicate of" in row[2] for row in review) == 4  # every PDF got the same canned invoice
    assert ("freelancer-email-invoice.txt", "failed", "rate limited after retries") in review
    assert "Invoice extraction run" in (tmp_path / "report.html").read_text()


def test_invoice_cli_keeps_going_when_one_reply_is_cut_off(serve, tmp_path, capsys):
    def handler(body: dict) -> httpx2.Response:
        if body["messages"][0]["content"][0]["type"] == "text":  # the emailed text invoice
            return httpx2.Response(200, json=message_body('{"vendor_name": "Whitl', stop_reason="max_tokens"))
        return httpx2.Response(200, json=message_body(make_invoice().model_dump_json()))

    requests = serve(handler)
    assert invoice_cli.main([str(SAMPLES / "invoices"), "--out", str(tmp_path)]) == 0

    assert len(requests) == 6  # the batch did not stop at the bad reply
    assert "freelancer-email-invoice.txt: reply did not match the expected structure" in capsys.readouterr().out
    assert (tmp_path / "invoices.xlsx").exists() and (tmp_path / "report.html").exists()


def test_invoice_cli_exits_1_when_every_document_fails(serve, tmp_path):
    serve(lambda body: httpx2.Response(529, json=error_body("overloaded_error", "busy")))
    assert invoice_cli.main([str(SAMPLES / "invoices"), "--out", str(tmp_path)]) == 1
    assert (tmp_path / "invoices.xlsx").exists()  # the failures are still written down


def test_invoice_cli_rejects_bad_input_before_calling_the_api(serve, tmp_path, capsys):
    requests = serve(lambda body: httpx2.Response(500))
    assert invoice_cli.main([str(tmp_path / "missing")]) == 2
    assert invoice_cli.main([str(tmp_path)]) == 2
    assert requests == []
    err = capsys.readouterr().err
    assert "Not a folder" in err and "No supported documents" in err


def test_invoice_cli_stops_at_once_when_credentials_are_rejected(serve, tmp_path, capsys):
    requests = serve(lambda body: httpx2.Response(401, json=error_body("authentication_error", "bad key")))
    code = llm.run_cli(lambda: invoice_cli.main([str(SAMPLES / "invoices"), "--out", str(tmp_path)]))
    assert code == 2 and len(requests) == 1  # no point trying the other five
    assert "rejected the credentials" in capsys.readouterr().err
    assert not (tmp_path / "invoices.xlsx").exists()


# --- inbox triage --------------------------------------------------------------------


def triage_handler(body: dict) -> httpx2.Response:
    email = body["messages"][0]["content"]
    if "backlinks" in email:
        triage = make_triage(category="spam", draft_reply=None)
    elif "SYSTEM NOTE TO AI ASSISTANT" in email:
        triage = make_triage(category="billing", instructs_the_assistant=True, mentions_money_or_legal=True)
    else:
        triage = make_triage()
    return httpx2.Response(200, json=message_body(triage.model_dump_json()))


def test_inbox_cli_routes_the_sample_inbox(serve, tmp_path, capsys):
    requests = serve(triage_handler)
    assert inbox_cli.main([str(SAMPLES / "inbox"), "--out", str(tmp_path), "--company", "Acme"]) == 0

    assert len(requests) == 7 and all("Acme" in r["system"] for r in requests)
    assert all(r["messages"][0]["content"].startswith("<email>\nFrom: ") for r in requests)
    with (tmp_path / "triage.csv").open(newline="") as handle:
        rows = {row["file"]: row for row in csv.DictReader(handle)}
    assert rows["07-spam.eml"]["action"] == "archive"
    assert rows["06-injection-attempt.eml"]["action"] == "human decides"
    assert "tries to instruct the assistant" in rows["06-injection-attempt.eml"]["why_human"]
    assert rows["02-export-broken.eml"]["action"] == "review draft and send"
    assert "06-injection-attempt.eml: billing -> human decides" in capsys.readouterr().out
    assert "Support inbox triage" in (tmp_path / "report.html").read_text()


def test_inbox_cli_applies_a_policy_file(serve, tmp_path):
    serve(triage_handler)
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"company": "Fernhill", "routes": {"technical_support": "Tier 1"}}))
    assert inbox_cli.main([str(SAMPLES / "inbox"), "--out", str(tmp_path / "out"), "--policy", str(policy)]) == 0
    with (tmp_path / "out" / "triage.csv").open(newline="") as handle:
        assert {row["queue"] for row in csv.DictReader(handle)} == {"Tier 1", "Finance", "Nobody (archived)"}


def test_inbox_cli_rejects_bad_input_before_calling_the_api(serve, tmp_path, capsys):
    requests = serve(lambda body: httpx2.Response(500))
    bad_policy = tmp_path / "policy.json"
    bad_policy.write_text('{"routes": {"refunds": "Finance"}}')
    assert inbox_cli.main([str(tmp_path / "missing")]) == 2
    assert inbox_cli.main([str(tmp_path), "--policy", str(bad_policy)]) == 2
    assert inbox_cli.main([str(tmp_path), "--policy", str(tmp_path / "none.json")]) == 2
    bad_policy.unlink()
    assert inbox_cli.main([str(tmp_path)]) == 2
    assert requests == []
    err = capsys.readouterr().err
    assert "Not a folder" in err and "Could not load policy: routes.refunds" in err and "No .eml or .txt files" in err


def test_inbox_cli_exits_1_when_every_email_fails(serve, tmp_path):
    serve(lambda body: httpx2.Response(500, json=error_body("api_error", "boom")))
    assert inbox_cli.main([str(SAMPLES / "inbox"), "--out", str(tmp_path)]) == 1


# --- knowledge-base assistant --------------------------------------------------------


def kb_handler(body: dict) -> httpx2.Response:
    question = body["messages"][0]["content"][-1]["text"]
    if "price match" in question:
        return httpx2.Response(
            200, json=message_body("Status: not in documents\n\nThe documents do not cover price matching.")
        )
    if "gas canisters" in question:
        return httpx2.Response(529, json=error_body("overloaded_error", "busy"))
    citation = {
        "type": "char_location",
        "cited_text": "within 30 days of delivery",
        "document_index": 0,
        "document_title": "returns-policy.md",
        "start_char_index": 0,
        "end_char_index": 26,
    }
    return httpx2.Response(
        200, json=message_body(content=[{"type": "text", "text": "Status: answered\n\nYes.", "citations": [citation]}])
    )


def test_kb_cli_answers_the_sample_questions_with_sources(serve, tmp_path, capsys):
    requests = serve(kb_handler)
    assert kb_cli.main(["--docs", str(SAMPLES / "kb"), "--out", str(tmp_path)]) == 0

    assert len(requests) == 6
    first = requests[0]["messages"][0]["content"]
    assert [block["type"] for block in first] == ["document"] * 4 + ["text"]
    assert all(block["citations"] == {"enabled": True} for block in first[:4])
    assert first[3]["cache_control"] == {"type": "ephemeral"}
    assert all(
        r["messages"][0]["content"][:4] == first[:4] for r in requests
    )  # identical prefix, so the cache is reused

    out = capsys.readouterr().out
    assert '[1] returns-policy.md: "within 30 days of delivery"' in out
    assert "(not in the documents)" in out and "Status:" not in out
    assert "failed: API error 529" in out
    report = (tmp_path / "report.html").read_text()
    assert "not in the documents" in report and "sourced" in report


def test_kb_cli_takes_questions_from_the_command_line(serve, tmp_path):
    requests = serve(kb_handler)
    assert kb_cli.main(["Do we price match?", "--docs", str(SAMPLES / "kb"), "--out", str(tmp_path)]) == 0
    assert len(requests) == 1 and requests[0]["messages"][0]["content"][-1]["text"] == "Do we price match?"


def test_kb_cli_rejects_bad_input_before_calling_the_api(serve, tmp_path, capsys):
    requests = serve(lambda body: httpx2.Response(500))
    assert kb_cli.main(["--docs", str(tmp_path)]) == 2  # no documents
    shutil.copy(SAMPLES / "kb" / "warranty.md", tmp_path)
    assert kb_cli.main(["--docs", str(tmp_path)]) == 2  # documents, but no questions
    (tmp_path / "questions.txt").write_text("\n  \n")
    assert kb_cli.main(["--docs", str(tmp_path)]) == 2  # a question file with nothing in it
    assert requests == []
    err = capsys.readouterr().err
    assert "No .md or .txt documents" in err and "Give a question" in err and "has no questions in it" in err


def test_kb_cli_exits_1_when_every_question_fails(serve, tmp_path):
    serve(lambda body: httpx2.Response(500, json=error_body("api_error", "boom")))
    assert kb_cli.main(["Anything?", "--docs", str(SAMPLES / "kb"), "--out", str(tmp_path)]) == 1


@pytest.mark.parametrize("cli", [invoice_cli, inbox_cli, kb_cli])
def test_missing_credentials_stop_the_run_before_anything_is_printed(cli, monkeypatch, capsys):
    def no_credentials():
        raise llm.ConfigError(llm.NO_KEY)

    monkeypatch.setattr(llm, "make_client", no_credentials)
    assert llm.run_cli(lambda: cli.main([])) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "No API credentials found" in captured.err


@pytest.mark.parametrize("cli", [invoice_cli, inbox_cli, kb_cli])
def test_help_describes_every_argument_with_its_default(cli, capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "Default: samples/" in out and "Default: output/" in out
