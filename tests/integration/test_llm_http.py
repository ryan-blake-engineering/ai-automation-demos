"""The real SDK call path against a fake HTTP server: request shape, parsing and error mapping."""

from __future__ import annotations

from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from helpers import SAMPLES, error_body, fake_client, json_of, make_invoice, message_body

from automation_demos.common import llm
from automation_demos.invoice_extractor import pipeline
from automation_demos.invoice_extractor.schema import Invoice


def always(status: int, body: dict) -> anthropic.Anthropic:
    return fake_client(lambda request: httpx2.Response(status, json=body))


def test_structured_call_sends_a_schema_and_returns_a_validated_object():
    captured = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured["request"] = request
        return httpx2.Response(200, json=message_body(make_invoice().model_dump_json()))

    usage = llm.Usage()
    content = pipeline.build_content(SAMPLES / "invoices" / "kestrel-cloud-2026-118.pdf")
    result = llm.structured(fake_client(handler), system="system text", content=content, schema=Invoice, usage=usage)

    request, body = captured["request"], json_of(captured["request"])
    assert isinstance(result, Invoice) and result.invoice_number == "INV-2041"
    assert request.url.path == "/v1/messages"
    assert body["model"] == llm.MODEL and body["system"] == "system text"
    assert body["output_config"]["effort"] == llm.EFFORT
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "line_items" in body["output_config"]["format"]["schema"]["properties"]
    assert body["messages"][0]["role"] == "user"
    assert body["messages"][0]["content"][0]["source"]["media_type"] == "application/pdf"
    assert "thinking" not in body and "temperature" not in body  # both are rejected or fixed on current models
    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (1, 1200, 300)


def test_fallback_is_requested_by_default_and_can_be_switched_off(monkeypatch):
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append((json_of(request).get("fallbacks"), request.headers.get("anthropic-beta", "")))
        return httpx2.Response(200, json=message_body("ok"))

    client = fake_client(handler)
    llm.create(client, system="s", content="q", usage=llm.Usage())
    monkeypatch.setattr(llm, "USE_FALLBACKS", False)
    llm.create(client, system="s", content="q", usage=llm.Usage())

    assert seen[0][0] == "default" and llm.FALLBACK_BETA in seen[0][1]
    assert seen[1][0] is None and llm.FALLBACK_BETA not in seen[1][1]


def test_free_text_call_returns_the_response_with_citations():
    block = {
        "type": "text",
        "text": "Refunds take 5 working days.",
        "citations": [
            {
                "type": "char_location",
                "cited_text": "within 5 working days",
                "document_index": 0,
                "document_title": "returns-policy.md",
                "start_char_index": 10,
                "end_char_index": 31,
            }
        ],
    }
    response = llm.create(always(200, message_body(content=[block])), system="s", content="q", usage=llm.Usage())
    assert response.content[0].citations[0].document_title == "returns-policy.md"


@pytest.mark.parametrize(
    ("text", "stop_reason"),
    [
        ('{"document_type": "invoice"}', "end_turn"),  # valid JSON, fields missing
        ('{"vendor_name": "Harbour Off', "max_tokens"),  # cut off mid-value
        ("", "refusal"),  # declined, no JSON at all
    ],
)
def test_a_structured_reply_that_cannot_be_parsed_is_a_recorded_failure(text, stop_reason):
    client = always(200, message_body(text, stop_reason=stop_reason))
    with pytest.raises(llm.LLMError, match="did not match the expected structure"):
        llm.structured(client, system="s", content="q", schema=Invoice, usage=llm.Usage())


@pytest.mark.parametrize(
    ("stop_reason", "message"),
    [("refusal", "model declined the request"), ("max_tokens", "cut off at the output limit")],
)
def test_incomplete_responses_are_recorded_failures(stop_reason, message):
    usage = llm.Usage()
    with pytest.raises(llm.LLMError, match=message):
        llm.create(always(200, message_body("partial", stop_reason=stop_reason)), system="s", content="q", usage=usage)
    assert usage.calls == 1  # the call was still billed, so it is still counted


@pytest.mark.parametrize(
    ("status", "kind", "expected", "retryable"),
    [
        (400, "invalid_request_error", "request rejected: ", False),
        (403, "permission_error", "API key lacks permission", False),
        (429, "rate_limit_error", "rate limited after retries", True),
        (500, "api_error", "API error 500", True),
        (529, "overloaded_error", "API error 529", True),
        (404, "not_found_error", "API error 404", False),
    ],
)
def test_api_errors_become_recorded_failures(status, kind, expected, retryable):
    with pytest.raises(llm.LLMError, match=expected) as excinfo:
        llm.create(always(status, error_body(kind, "details")), system="s", content="q", usage=llm.Usage())
    assert excinfo.value.retryable is retryable


def test_network_failure_is_a_retryable_recorded_failure():
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused")

    with pytest.raises(llm.LLMError, match="network error") as excinfo:
        llm.create(fake_client(handler), system="s", content="q", usage=llm.Usage())
    assert excinfo.value.retryable


def test_rejected_credentials_stop_the_run():
    client = always(401, error_body("authentication_error", "invalid x-api-key"))
    with pytest.raises(llm.ConfigError, match="rejected the credentials"):
        llm.create(client, system="s", content="q", usage=llm.Usage())


@pytest.fixture
def no_credentials(monkeypatch, tmp_path):
    """An environment with no API key, token or stored profile."""
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))


def test_missing_credentials_stop_the_run(no_credentials):
    with pytest.raises(llm.ConfigError, match="credentials"):
        llm.structured(llm.make_client(), system="s", content="q", schema=Invoice, usage=llm.Usage())
    with pytest.raises(llm.ConfigError, match="credentials"):
        llm.create(llm.make_client(), system="s", content="q", usage=llm.Usage())


def test_unrelated_type_errors_are_not_mistaken_for_missing_credentials():
    def create(**kwargs):
        raise TypeError("something else entirely")

    broken = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    with pytest.raises(TypeError, match="something else"):
        llm.create(broken, system="s", content="q", usage=llm.Usage())


def test_production_client_retries_transient_failures(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert llm.make_client().max_retries == 4
