"""Shared helpers: usage accounting, CLI wrapper and HTML building blocks."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from automation_demos.common import html, llm


def response(model="claude-opus-5-5", **usage) -> SimpleNamespace:
    defaults = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_creation_input_tokens": None,
        "cache_read_input_tokens": None,
    }
    return SimpleNamespace(model=model, usage=SimpleNamespace(**{**defaults, **usage}))


def test_usage_accumulates_across_calls_and_prices_cache_tokens_at_their_own_rates():
    usage = llm.Usage()
    usage.add(response(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=5000))
    usage.add(response(input_tokens=1000, output_tokens=300, cache_read_input_tokens=5000))
    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (2, 12000, 500)
    # 2000 x $4 fresh + 5000 x $5 written + 5000 x $0.20 read + 500 x $20 output, per million tokens
    assert usage.estimated_cost() == pytest.approx(0.044)
    assert usage.summary() == "2 model calls, 12,000 input and 500 output tokens, about $0.044"


def test_each_call_is_priced_by_the_model_that_answered_it():
    usage = llm.Usage()
    usage.add(response(model="claude-opus-5-5", input_tokens=1_000_000))
    usage.add(response(model="claude-haiku-5-5-20260815", input_tokens=50_000))  # a dated ID still matches
    assert usage.estimated_cost() == pytest.approx(4.00 + 0.005)


def test_haiku_charges_its_higher_rate_once_the_prompt_passes_100k_tokens():
    small, large = llm.Usage(), llm.Usage()
    small.add(response(model="claude-haiku-5-5", input_tokens=100_000, output_tokens=1000))
    large.add(
        response(model="claude-haiku-5-5", input_tokens=60_000, cache_read_input_tokens=40_001, output_tokens=1000)
    )
    assert small.estimated_cost() == pytest.approx(0.0105)
    assert large.estimated_cost() == pytest.approx(5 * (60_000 * 0.10 + 40_001 * 0.01 + 1000 * 0.50) / 1_000_000)


def test_cost_is_omitted_when_any_call_has_no_known_price():
    usage = llm.Usage()
    usage.add(response(model="some-future-model", input_tokens=10, output_tokens=5))
    assert usage.estimated_cost() is None
    assert usage.summary() == "1 model call, 10 input and 5 output tokens"


def test_run_cli_passes_through_the_exit_code():
    assert llm.run_cli(lambda: 0) == 0
    assert llm.run_cli(lambda: 1) == 1


def test_run_cli_turns_setup_problems_into_exit_code_2(capsys):
    def main() -> int:
        raise llm.ConfigError(llm.NO_KEY)

    assert llm.run_cli(main) == 2
    assert "No API credentials found" in capsys.readouterr().err


def test_page_is_self_contained_and_escapes_its_text():
    page = html.page("A <title>", "sub & title", "<p>body</p>", "foot <er>")
    assert page.startswith("<!DOCTYPE html>") and "<p>body</p>" in page
    assert "A &lt;title&gt;" in page and "sub &amp; title" in page and "foot &lt;er&gt;" in page
    assert "<script" not in page and "http" not in page  # no scripts, no external requests


def test_html_helpers_escape_values():
    assert html.tag("<x>", "ok") == '<span class="tag ok">&lt;x&gt;</span>'
    assert "<b>3 &amp; 4</b><span>Docs &lt;n&gt;</span>" in html.stats([("Docs <n>", "3 & 4")])


def test_nowrap_escapes_its_text():
    assert html.nowrap("<2026-11-03>") == '<span class="nowrap">&lt;2026-11-03&gt;</span>'


def test_table_escapes_headers_marks_numeric_columns_and_trusts_cells():
    table = html.table(["Name <x>", "Total"], [["<i>a</i>", "5"]], numeric={1})
    assert "<th>Name &lt;x&gt;</th>" in table
    assert "<td><i>a</i></td>" in table and '<td class="num">5</td>' in table
