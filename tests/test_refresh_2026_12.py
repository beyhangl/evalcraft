"""Price and retirement data as published by the providers on 2026-12-02."""

from __future__ import annotations

from datetime import date

import pytest

from evalcraft.adapters.anthropic_adapter import _estimate_cost as anthropic_cost
from evalcraft.adapters.openai_adapter import _estimate_cost as openai_cost
from evalcraft.core.models import Cassette, Span, SpanKind
from evalcraft.staleness import StalenessChecker, find_retirement
from evalcraft.staleness.retirements import CALENDAR_DATE

M = 1_000_000


@pytest.mark.parametrize("model,inp,out", [
    ("claude-fable-5-2", 8.0, 40.0),
    ("claude-mythos-5-2", 8.0, 40.0),
    ("claude-haiku-5-5", 0.10, 0.50),
    ("claude-sonnet-5-5", 2.0, 10.0),
])
def test_anthropic_prices(model, inp, out):
    assert anthropic_cost(model, M, M) == pytest.approx(inp + out)


@pytest.mark.parametrize("model,inp,out", [
    ("gpt-6.2-astra", 8.0, 40.0),
    ("gpt-6.2-sol", 2.0, 10.0),
    ("gpt-6.1-terra", 1.0, 5.0),
    ("gpt-5.6-sol", 5.0, 30.0),
    ("gpt-5.5-pro", 30.0, 180.0),
    ("gpt-5.2-pro", 21.0, 168.0),
])
def test_openai_prices(model, inp, out):
    assert openai_cost(model, M, M) == pytest.approx(inp + out)


@pytest.mark.parametrize("cost,model,expected", [
    (anthropic_cost, "claude-fable-5-2", 0.20),
    (anthropic_cost, "claude-sonnet-5-5", 0.10),
    (openai_cost, "gpt-6.2-astra", 0.40),
    (openai_cost, "gpt-4o", 1.25),
    (openai_cost, "gpt-4o-mini-2024-07-18", 0.075),
])
def test_cache_read_rates(cost, model, expected):
    assert cost(model, 0, 0, cache_read_tokens=M) == pytest.approx(expected)


def test_calendar_is_current():
    assert date(2026, 12, 2) == CALENDAR_DATE


@pytest.mark.parametrize("model,retires,replacement", [
    ("claude-opus-4-5", "2027-01-22", "claude-opus-5-5"),
    ("claude-opus-4-5-20251101", "2027-01-22", "claude-opus-5-5"),
    ("gpt-4o-2024-08-06", "2027-01-14", "gpt-6-luna"),
    ("gpt-4.1-mini-2025-04-14", "2027-01-14", "gpt-6-luna"),
    ("gpt-5", "2026-12-11", None),
    ("o3-2025-04-16", "2026-12-11", None),
    ("o3-pro", "2026-12-11", None),
    ("gpt-5.1", "2027-04-01", "gpt-6.2-sol"),
    ("gpt-5.5-cyber-preview", "2027-02-01", None),
])
def test_new_retirements(model, retires, replacement):
    found = find_retirement(model)
    assert found is not None and found.retires_on.isoformat() == retires
    assert found.replacement == replacement


def test_aliases_that_keep_running_are_not_flagged():
    # Only the dated GPT-4o and GPT-4.1 snapshots retire, not the aliases.
    assert find_retirement("gpt-4o") is None
    assert find_retirement("gpt-4.1") is None
    assert find_retirement("gpt-5.5") is None


def test_gpt5_recording_warns_before_the_shutdown():
    cassette = Cassette(name="c")
    cassette.add_span(Span(kind=SpanKind.LLM_RESPONSE, model="gpt-5", output="ok"))
    report = StalenessChecker(today=date(2026, 12, 2)).check(cassette)
    finding = next(f for f in report.findings if f.category == "model_retiring")
    assert finding.metadata["days_left"] == 9
    report = StalenessChecker(today=date(2026, 12, 12)).check(cassette)
    assert report.has_critical
