"""Tests for the regex fast-path in MCP/skills.py.

These cover the pure parsing layer (parse_date, parse_query, _detect_mode,
_iata, _split_trailing_date). No MCP subprocesses are spawned, no network
is hit — every function under test is deterministic given a fixed `today`.
"""
from __future__ import annotations

from datetime import date

import pytest

from MCP import skills as skills_mod
from MCP.skills import (
    _detect_mode,
    _iata,
    _split_trailing_date,
    parse_date,
    parse_query,
)


TODAY = date(2026, 5, 14)  # a Thursday


# ---------- parse_date ----------

class TestParseDate:
    def test_iso(self):
        assert parse_date("2026-05-20", today=TODAY) == date(2026, 5, 20)

    def test_today_tomorrow(self):
        assert parse_date("today", today=TODAY) == TODAY
        assert parse_date("tomorrow", today=TODAY) == date(2026, 5, 15)
        assert parse_date("day after tomorrow", today=TODAY) == date(2026, 5, 16)

    def test_empty_returns_today(self):
        assert parse_date("", today=TODAY) == TODAY
        assert parse_date("   ", today=TODAY) == TODAY

    def test_next_weekday(self):
        # TODAY is Thursday (2026-05-14). "next monday" → 2026-05-18.
        assert parse_date("next monday", today=TODAY) == date(2026, 5, 18)
        # "this friday" → tomorrow's tomorrow (2026-05-15 is Fri).
        assert parse_date("this friday", today=TODAY) == date(2026, 5, 15)

    def test_bare_weekday_picks_next_occurrence(self):
        # "friday" from Thursday → next day, not 7 days later.
        assert parse_date("friday", today=TODAY) == date(2026, 5, 15)
        # "thursday" from Thursday → 7 days later (not today).
        assert parse_date("thursday", today=TODAY) == date(2026, 5, 21)

    def test_in_n_days(self):
        assert parse_date("in 3 days", today=TODAY) == date(2026, 5, 17)
        assert parse_date("in 2 weeks", today=TODAY) == date(2026, 5, 28)
        assert parse_date("in 1 day", today=TODAY) == date(2026, 5, 15)

    def test_month_day_variants(self):
        assert parse_date("may 20", today=TODAY) == date(2026, 5, 20)
        assert parse_date("20 may", today=TODAY) == date(2026, 5, 20)
        assert parse_date("May 20 2027", today=TODAY) == date(2027, 5, 20)
        assert parse_date("20 may 2027", today=TODAY) == date(2027, 5, 20)
        # abbreviations
        assert parse_date("jun 5", today=TODAY) == date(2026, 6, 5)

    def test_past_month_day_rolls_to_next_year(self):
        # April already passed in May → rolls to 2027.
        assert parse_date("april 10", today=TODAY) == date(2027, 4, 10)

    def test_invalid_returns_none(self):
        assert parse_date("nonsense", today=TODAY) is None
        assert parse_date("2026-13-40", today=TODAY) is None
        assert parse_date("february 30", today=TODAY) is None

    # ---- French ----

    def test_french_today_tomorrow(self):
        assert parse_date("aujourd'hui", today=TODAY) == TODAY
        assert parse_date("demain", today=TODAY) == date(2026, 5, 15)
        assert parse_date("après-demain", today=TODAY) == date(2026, 5, 16)
        assert parse_date("apres-demain", today=TODAY) == date(2026, 5, 16)
        assert parse_date("hier", today=TODAY) == date(2026, 5, 13)

    def test_french_weekday_postfix(self):
        # TODAY is Thursday. French "X prochain" = next upcoming X (not
        # necessarily next week). So vendredi prochain from Thursday is
        # tomorrow's Friday (2026-05-15), not 2026-05-22.
        assert parse_date("lundi prochain", today=TODAY) == date(2026, 5, 18)
        assert parse_date("vendredi prochain", today=TODAY) == date(2026, 5, 15)

    def test_french_weekday_ce(self):
        # "ce vendredi" → tomorrow (Friday, 2026-05-15).
        assert parse_date("ce vendredi", today=TODAY) == date(2026, 5, 15)
        # "ce jeudi" from Thursday → next Thursday (not today).
        assert parse_date("ce jeudi", today=TODAY) == date(2026, 5, 21)

    def test_french_bare_weekday(self):
        assert parse_date("lundi", today=TODAY) == date(2026, 5, 18)
        assert parse_date("dimanche", today=TODAY) == date(2026, 5, 17)

    def test_french_in_n_days(self):
        assert parse_date("dans 3 jours", today=TODAY) == date(2026, 5, 17)
        assert parse_date("dans 2 semaines", today=TODAY) == date(2026, 5, 28)
        assert parse_date("dans 1 jour", today=TODAY) == date(2026, 5, 15)

    def test_french_month_day(self):
        assert parse_date("15 mai", today=TODAY) == date(2026, 5, 15)
        assert parse_date("15 mai 2027", today=TODAY) == date(2027, 5, 15)
        # Unaccented month
        assert parse_date("5 aout", today=TODAY) == date(2026, 8, 5)
        # Accented month
        assert parse_date("5 août", today=TODAY) == date(2026, 8, 5)


# ---------- _iata ----------

class TestIata:
    def test_known_cities(self):
        assert _iata("Paris") == "CDG"
        assert _iata("paris") == "CDG"
        assert _iata("  LYON  ") == "LYS"
        assert _iata("Barcelona") == "BCN"

    def test_empty_returns_none_without_network(self, monkeypatch):
        # Empty input must short-circuit BEFORE the Duffel fallback —
        # otherwise we'd hit the network on every blank string.
        _block_duffel(monkeypatch)
        assert _iata("") is None
        assert _iata("   ") is None

    def test_unknown_city_no_key_returns_none(self, monkeypatch):
        # No DUFFEL key → fallback short-circuits → None, no network call.
        monkeypatch.delenv("DUFFEL_API_KEY_LIVE", raising=False)
        skills_mod._iata_from_duffel.cache_clear()
        assert _iata("Atlantis") is None

    def test_duffel_fallback_succeeds(self, monkeypatch):
        # Static dict misses "Toulon" → falls back to Duffel → mocked
        # response returns the right IATA.
        skills_mod._iata_from_duffel.cache_clear()
        monkeypatch.setenv("DUFFEL_API_KEY_LIVE", "fake_token")
        _mock_duffel(monkeypatch, {
            "data": [
                {"type": "city", "iata_code": "TLN", "name": "Toulon"},
                {"type": "airport", "iata_code": "TLN", "name": "Toulon–Hyères"},
            ]
        })
        assert _iata("Toulon") == "TLN"

    def test_duffel_fallback_prefers_airport(self, monkeypatch):
        # Duffel returns city-level first, then airport — we should
        # pick the airport entry.
        skills_mod._iata_from_duffel.cache_clear()
        monkeypatch.setenv("DUFFEL_API_KEY_LIVE", "fake_token")
        _mock_duffel(monkeypatch, {
            "data": [
                {"type": "city",    "iata_code": "NYC", "name": "New York"},
                {"type": "airport", "iata_code": "JFK", "name": "John F Kennedy"},
            ]
        })
        assert _iata("New York") == "JFK"

    def test_duffel_fallback_network_error_returns_none(self, monkeypatch):
        # Any exception inside the Duffel call → None (no crash).
        skills_mod._iata_from_duffel.cache_clear()
        monkeypatch.setenv("DUFFEL_API_KEY_LIVE", "fake_token")

        def _boom(*a, **k):
            raise RuntimeError("network down")

        import httpx
        monkeypatch.setattr(httpx, "get", _boom)
        assert _iata("Atlantis") is None


# ---------- _detect_mode ----------

class TestDetectMode:
    def test_single_mode_wins(self):
        assert _detect_mode("flights from Paris to Lyon") == "flight"
        assert _detect_mode("TGV from Paris to Bordeaux") == "train"
        assert _detect_mode("bus to Berlin") == "bus"

    def test_multiple_modes_become_plan(self):
        assert _detect_mode("flights or trains to Madrid") == "plan"

    def test_bare_route_defaults_to_plan(self):
        assert _detect_mode("Paris to Lyon") == "plan"

    def test_explicit_plan_keywords(self):
        assert _detect_mode("plan a trip from Paris to Lyon") == "plan"
        assert _detect_mode("best way from Paris to Lyon") == "plan"

    def test_french_mode_keywords(self):
        assert _detect_mode("vol Paris Lyon") == "flight"
        assert _detect_mode("avion vers Lyon") == "flight"
        assert _detect_mode("autocar Paris Lyon") == "bus"
        assert _detect_mode("voyage Paris Lyon") == "plan"
        assert _detect_mode("itinéraire Paris Lyon") == "plan"
        assert _detect_mode("meilleur moyen Paris Lyon") == "plan"


# ---------- _split_trailing_date ----------

class TestSplitTrailingDate:
    def test_no_trailing_date(self):
        assert _split_trailing_date("Lille Europe", TODAY) == ("Lille Europe", "")

    def test_iso_suffix(self):
        assert _split_trailing_date("Lyon 2026-05-20", TODAY) == ("Lyon", "2026-05-20")

    def test_word_suffix(self):
        assert _split_trailing_date("Lyon tomorrow", TODAY) == ("Lyon", "tomorrow")
        assert _split_trailing_date("Lyon next monday", TODAY) == ("Lyon", "next monday")

    def test_multiword_city_preserved(self):
        city, date_str = _split_trailing_date("Lille Europe next tuesday", TODAY)
        assert city == "Lille Europe"
        assert date_str == "next tuesday"

    def test_typo_recovery(self):
        # "tomorrw" → corrected to "tomorrow" and peeled off.
        city, date_str = _split_trailing_date("Lyon tomorrw", TODAY)
        assert city == "Lyon"
        assert date_str == "tomorrow"


# ---------- parse_query (the headline function) ----------

class TestParseQuery:
    def test_basic_from_to_on_date(self, monkeypatch):
        # parse_query uses date.today() internally; freeze it.
        _freeze_today(monkeypatch)
        out = parse_query("flights from Paris to Lyon on 2026-05-20")
        assert out == {
            "mode": "flight",
            "from": "Paris",
            "to": "Lyon",
            "date": date(2026, 5, 20),
        }

    def test_bare_route_defaults_to_plan_and_today(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("Paris to Lyon")
        assert out["mode"] == "plan"
        assert out["date"] == TODAY

    def test_trailing_date_without_on(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("trains from Paris to Bordeaux tomorrow")
        assert out["mode"] == "train"
        assert out["to"] == "Bordeaux"
        assert out["date"] == date(2026, 5, 15)

    def test_date_before_route(self, monkeypatch):
        # The date-anywhere pre-pass only kicks in cleanly when the route
        # is at the tail. Trailing modifiers ("by flight") would get glued
        # onto to_city — that's a known fast-path limitation.
        _freeze_today(monkeypatch)
        out = parse_query("on May 20 from Paris to Lyon")
        assert out is not None
        assert out["from"] == "Paris"
        assert out["to"] == "Lyon"
        assert out["date"] == date(2026, 5, 20)

    def test_punctuation_stripped_from_destination(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("Paris to Lyon?")
        assert out["to"] == "Lyon"

    def test_noise_words_in_destination_punt_to_llm(self, monkeypatch):
        _freeze_today(monkeypatch)
        # "Lyon what is the best route" should NOT parse — "what" is a noise token.
        assert parse_query("Paris to Lyon what is the best route") is None

    def test_past_date_punts_to_llm(self, monkeypatch):
        _freeze_today(monkeypatch)
        # 2026-01-01 is before TODAY (2026-05-14).
        assert parse_query("flights from Paris to Lyon on 2026-01-01") is None

    def test_unrecognized_date_punts_to_llm(self, monkeypatch):
        _freeze_today(monkeypatch)
        assert parse_query("flights from Paris to Lyon on the third weekend of June") is None

    def test_empty_input(self):
        assert parse_query("") is None
        assert parse_query("   ") is None

    def test_no_route_returns_none(self, monkeypatch):
        _freeze_today(monkeypatch)
        assert parse_query("what's the weather like in Paris") is None

    def test_multiword_city(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("trains from Paris to Aix en Provence tomorrow")
        assert out is not None
        assert out["to"] == "Aix en Provence"

    def test_trailing_time_of_day_stripped(self, monkeypatch):
        _freeze_today(monkeypatch)
        for q, expected_date in [
            ("flights from Paris to Lyon morning", TODAY),
            ("flights from Paris to Lyon evening", TODAY),
            ("flights from Paris to Lyon afternoon", TODAY),
        ]:
            out = parse_query(q)
            assert out is not None, q
            assert out["to"] == "Lyon", f"{q} → to={out['to']!r}"
            assert out["date"] == expected_date

    def test_time_of_day_combined_with_date(self, monkeypatch):
        _freeze_today(monkeypatch)
        # "Lyon tomorrow morning" → peel "morning" → "Lyon tomorrow" → date=tomorrow
        out = parse_query("flights from Paris to Lyon tomorrow morning")
        assert out is not None
        assert out["to"] == "Lyon"
        assert out["date"] == date(2026, 5, 15)

    def test_legit_multiword_city_kept_when_duffel_resolves(self, monkeypatch):
        # When the FULL string resolves via Duffel, shrink doesn't fire.
        _freeze_today(monkeypatch)
        skills_mod._iata_from_duffel.cache_clear()
        monkeypatch.setenv("DUFFEL_API_KEY_LIVE", "fake_token")
        _mock_duffel(monkeypatch, {"data": [
            {"type": "airport", "iata_code": "LYS", "name": "Lyon Saint-Exupéry"},
        ]})
        out = parse_query("flights from Paris to Lyon Saint-Exupery")
        assert out is not None
        assert out["to"] == "Lyon Saint-Exupery"

    def test_unknown_trailing_word_shrunk_to_known_city(self, monkeypatch):
        # User's underlying complaint: "Paris to Lyon <anything>" used to
        # leave the junk glued onto to_city, missing the IATA lookup.
        # Shrink now strips it down to the known prefix.
        _freeze_today(monkeypatch)
        monkeypatch.delenv("DUFFEL_API_KEY_LIVE", raising=False)
        skills_mod._iata_from_duffel.cache_clear()
        for q in [
            "flights from Paris to Lyon foo",
            "flights from Paris to Lyon next week",   # date phrase we don't parse
            "flights from Paris to Lyon something",
        ]:
            out = parse_query(q)
            assert out is not None, q
            assert out["to"] == "Lyon", f"{q} → to={out['to']!r}"

    def test_shrink_with_duffel_resolves_unknown_city(self, monkeypatch):
        # "Newyork" isn't in the static dict. Duffel mock returns JFK.
        _freeze_today(monkeypatch)
        skills_mod._iata_from_duffel.cache_clear()
        monkeypatch.setenv("DUFFEL_API_KEY_LIVE", "fake_token")
        _mock_duffel(monkeypatch, {"data": [
            {"type": "airport", "iata_code": "JFK", "name": "JFK"},
        ]})
        # "Newyork demain" → time/date peel pulls "demain" → "Newyork" → resolves
        out = parse_query("flights from Paris to Newyork demain")
        assert out is not None
        assert out["to"] == "Newyork"
        assert out["date"] == date(2026, 5, 15)

    # ---- French ----

    def test_french_demain_peels_off_city(self, monkeypatch):
        # The original failing case from the user report.
        _freeze_today(monkeypatch)
        out = parse_query("flights from Paris to Newyork demain")
        assert out is not None
        assert out["from"] == "Paris"
        assert out["to"] == "Newyork"  # "demain" was peeled off
        assert out["mode"] == "flight"
        assert out["date"] == date(2026, 5, 15)

    def test_french_apres_demain_peels(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("from Paris to Lyon après-demain")
        assert out is not None
        assert out["to"] == "Lyon"
        assert out["date"] == date(2026, 5, 16)

    def test_french_weekday_postfix_peels(self, monkeypatch):
        _freeze_today(monkeypatch)
        out = parse_query("from Paris to Lyon lundi prochain")
        assert out is not None
        assert out["to"] == "Lyon"
        assert out["date"] == date(2026, 5, 18)

    def test_french_time_of_day_peels(self, monkeypatch):
        _freeze_today(monkeypatch)
        for q in [
            "from Paris to Lyon matin",
            "from Paris to Lyon soir",
            "from Paris to Lyon après-midi",
        ]:
            out = parse_query(q)
            assert out is not None, q
            assert out["to"] == "Lyon", f"{q} → to={out['to']!r}"

    def test_french_time_of_day_combined_with_date(self, monkeypatch):
        _freeze_today(monkeypatch)
        # "Lyon demain matin" → peel "matin" → "Lyon demain" → peel "demain"
        out = parse_query("from Paris to Lyon demain matin")
        assert out is not None
        assert out["to"] == "Lyon"
        assert out["date"] == date(2026, 5, 15)


# ---------- helpers ----------

def _freeze_today(monkeypatch):
    """Pin `date.today()` inside MCP.skills so parse_query is deterministic."""

    class _FrozenDate(skills_mod._date):
        @classmethod
        def today(cls):
            return TODAY

    monkeypatch.setattr(skills_mod, "_date", _FrozenDate)


def _mock_duffel(monkeypatch, payload: dict):
    """Replace `httpx.get` so the Duffel fallback returns `payload`."""
    import httpx

    class _FakeResp:
        def __init__(self, data): self._data = data
        def raise_for_status(self): pass
        def json(self): return self._data

    monkeypatch.setattr(httpx, "get", lambda *a, **k: _FakeResp(payload))


def _block_duffel(monkeypatch):
    """Fail the test if Duffel is hit — for cases that must short-circuit."""
    import httpx

    def _no_net(*a, **k):
        raise AssertionError("Duffel was called when it shouldn't have been")

    monkeypatch.setattr(httpx, "get", _no_net)
