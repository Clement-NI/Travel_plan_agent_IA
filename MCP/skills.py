"""Skill-based fast path for common travel queries.

The LLM round-trip on Ollama Cloud is 5-20 seconds per turn. A "plan a
trip" query goes through 3-4 turns plus all the tool latency, ending up
around 30-50 seconds. For queries that match a well-known shape, we can
skip the LLM entirely:

  1. parse the user's free-text input with regex
  2. resolve dates + IATA codes deterministically
  3. invoke the MCP tools directly (`from MCP.Tools import TOOLS`)
  4. format the result and return

Total time: dominated by MCP subprocess spawn (~3s) + one API call per
tool (~2s) = ~5-8s for a single-mode query, ~10s for a "plan" query with
3 modes in parallel.

If the input doesn't match any known shape, `handle()` returns None and
the caller falls back to the full LLM agent path.
"""
from __future__ import annotations

import calendar
import difflib
import functools
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date as _date, timedelta
from typing import Optional


# Common single-word date phrases that users might typo. We fuzzy-match
# trailing words in the destination against this list with a tight
# similarity threshold — catches "tomorrw", "tomorrrow", "tommorow",
# "wednsday", etc., without hijacking legitimate city names that happen
# to vaguely resemble these.
_DATE_WORDS = (
    # English
    "today", "tomorrow", "yesterday",
    "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday",
    # French
    "aujourd'hui", "demain", "hier", "après-demain", "apres-demain",
    "lundi", "mardi", "mercredi", "jeudi",
    "vendredi", "samedi", "dimanche",
)


def _correct_date_typo(word: str) -> Optional[str]:
    """Return the closest match in `_DATE_WORDS` if `word` is a plausible
    typo (similarity >= 0.78), else None.

    The 0.78 threshold catches one-character drops/swaps ("tomorrw",
    "tommorow", "wednsday") while staying conservative enough not to
    misfire on station names like "Tomelloso" or city names like
    "Toronto".
    """
    if not word or word.lower() in _DATE_WORDS:
        return None
    matches = difflib.get_close_matches(word.lower(), _DATE_WORDS, n=1, cutoff=0.78)
    return matches[0] if matches else None


# ---------- city → IATA mapping (mirror of system prompt) ----------

IATA: dict[str, str] = {
    "paris": "CDG", "lyon": "LYS", "marseille": "MRS", "toulouse": "TLS",
    "nice": "NCE", "bordeaux": "BOD", "nantes": "NTE", "strasbourg": "SXB",
    "berlin": "BER", "madrid": "MAD", "barcelona": "BCN", "rome": "FCO",
    "milan": "MXP", "naples": "NAP", "london": "LHR", "amsterdam": "AMS",
    "frankfurt": "FRA", "munich": "MUC", "brussels": "BRU", "vienna": "VIE",
    "zurich": "ZRH", "geneva": "GVA", "lisbon": "LIS", "athens": "ATH",
    "copenhagen": "CPH", "stockholm": "ARN", "oslo": "OSL", "helsinki": "HEL",
    "dublin": "DUB", "warsaw": "WAW", "prague": "PRG", "budapest": "BUD",
    "istanbul": "IST",
}


# ---------- date phrase → ISO date ----------

_WEEKDAY = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
    # French
    "lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3,
    "vendredi": 4, "samedi": 5, "dimanche": 6,
}
_MONTH = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTH.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})  # jan/feb/...
# French months — both accented and unaccented spellings.
_MONTH.update({
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11,
    "décembre": 12, "decembre": 12,
})


def parse_date(phrase: str, *, today: Optional[_date] = None) -> Optional[_date]:
    """Convert a free-text date phrase to a `date`. Returns None on failure.

    Handled shapes (case-insensitive, English + French):
      • "2026-05-20"                              ISO date
      • "today" / "tomorrow" / "day after tomorrow"
      • "aujourd'hui" / "demain" / "après-demain" / "hier"
      • "next monday" / "this friday"             next/this <weekday>
      • "lundi prochain" / "ce vendredi"          French postfix modifier
      • "in 3 days" / "in 2 weeks"
      • "dans 3 jours" / "dans 2 semaines"
      • "may 20" / "20 may" / "20 mai 2027"       month-day variants
      • empty / None                              → today
    """
    today = today or _date.today()
    if not phrase or not phrase.strip():
        return today
    s = phrase.strip().lower()

    # ISO date
    iso_match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if iso_match:
        try:
            return _date(int(iso_match.group(1)),
                         int(iso_match.group(2)),
                         int(iso_match.group(3)))
        except ValueError:
            return None

    # ---- single-word today/tomorrow (EN + FR) ----
    if s in ("today", "aujourd'hui", "aujourdhui"):
        return today
    if s in ("tomorrow", "demain"):
        return today + timedelta(days=1)
    if s in (
        "day after tomorrow", "the day after tomorrow",
        "après-demain", "apres-demain", "après demain", "apres demain",
    ):
        return today + timedelta(days=2)
    if s in ("yesterday", "hier"):
        return today - timedelta(days=1)

    # ---- English prefix: next/this <weekday> ----
    m = re.fullmatch(r"(next|this|on|this coming|coming)\s+(\w+)", s)
    if m and m.group(2) in _WEEKDAY:
        target = _WEEKDAY[m.group(2)]
        delta = (target - today.weekday()) % 7
        if delta == 0 or m.group(1) == "next":
            delta = delta or 7
        return today + timedelta(days=delta)

    # ---- French postfix: <weekday> prochain/prochaine ----
    m = re.fullmatch(r"(\w+)\s+(prochain|prochaine)", s)
    if m and m.group(1) in _WEEKDAY:
        target = _WEEKDAY[m.group(1)]
        delta = (target - today.weekday()) % 7 or 7
        return today + timedelta(days=delta)

    # ---- French prefix: ce/cette <weekday> ----
    m = re.fullmatch(r"(?:ce|cette)\s+(\w+)", s)
    if m and m.group(1) in _WEEKDAY:
        target = _WEEKDAY[m.group(1)]
        delta = (target - today.weekday()) % 7
        delta = delta or 7
        return today + timedelta(days=delta)

    # ---- bare weekday name → next occurrence (EN + FR share _WEEKDAY) ----
    if s in _WEEKDAY:
        delta = (_WEEKDAY[s] - today.weekday()) % 7
        delta = delta or 7
        return today + timedelta(days=delta)

    # ---- "in N days/weeks" / "dans N jours/semaines" ----
    m = re.fullmatch(
        r"(?:in|dans)\s+(\d+)\s+(day|days|week|weeks|jour|jours|semaine|semaines)",
        s,
    )
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        is_week = "week" in unit or "semaine" in unit
        return today + timedelta(days=n * (7 if is_week else 1))

    # "may 20" / "may 20 2026" / "20 may" / "20 may 2026"
    for pat in (
        r"([a-zà-ÿ]+)\s+(\d{1,2})(?:\s+(\d{4}))?",   # may/août 20 [2026]
        r"(\d{1,2})\s+([a-zà-ÿ]+)(?:\s+(\d{4}))?",   # 20 may/août [2026]
    ):
        m = re.fullmatch(pat, s)
        if m:
            groups = m.groups()
            if groups[0].isdigit():
                day, month_name, year = int(groups[0]), groups[1], groups[2]
            else:
                month_name, day, year = groups[0], int(groups[1]), groups[2]
            if month_name not in _MONTH:
                continue
            month = _MONTH[month_name]
            year_int = int(year) if year else today.year
            try:
                d = _date(year_int, month, day)
            except ValueError:
                return None
            # If month/day already passed THIS year and the user didn't
            # explicitly give a year, bump to next year.
            if not year and d < today:
                d = _date(year_int + 1, month, day)
            return d

    return None


# ---------- query → (mode, from_city, to_city, date) ----------

# Mode keywords. Order matters — more specific first.
_MODE_KEYWORDS = {
    "train":  r"\b(tgv|train|trains|rail|sncf|ouigo|intercit[ée]s|ter)\b",
    "flight": r"\b(flight|flights|fly|flying|plane|airline|airfare|airplane|"
              r"vol|vols|avion|avions)\b",
    "bus":    r"\b(bus|buses|coach|flixbus|autobus|autocar|autocars)\b",
    "plan":   r"\b(plan|planning|itinerary|trip|options|alternatives|"
              r"all options|best way|how (?:to|do i) get|"
              r"voyage|voyager|trajet|itin[ée]raire|comment aller|"
              r"comment se rendre|meilleur moyen)\b",
}


def _detect_mode(text: str) -> str:
    """Pick the most specific transport mode the query asks about.

    Single explicit mode wins. Multiple mentioned → 'plan'. None → 'plan'
    (default for bare "X to Y").
    """
    s = text.lower()
    hits = [m for m, pat in _MODE_KEYWORDS.items() if re.search(pat, s) and m != "plan"]
    if len(hits) == 1:
        return hits[0]
    if len(hits) >= 2:
        return "plan"
    if re.search(_MODE_KEYWORDS["plan"], s):
        return "plan"
    return "plan"  # bare "X to Y" defaults to plan


# Match "<stuff> from CITY to CITY [on/for DATE]" with non-greedy capture.
# `to` allows digits / hyphens / dots so a bare-trailing date phrase like
# "2026-05-25" or "May 25" gets captured into `to`; `_split_trailing_date`
# peels it off afterwards.
_ROUTE_RE = re.compile(
    r"\bfrom\s+(?P<from>[A-Za-zÀ-ÿ\-'\s]+?)\s+to\s+(?P<to>[A-Za-zÀ-ÿ\d\-'\.\s]+?)"
    r"(?:\s+(?:on|for|at)\s+(?P<date>.+?))?\s*\??\s*$",
    re.IGNORECASE,
)
# Also accept "CITY to CITY [trailing date]" without "from" prefix.
# `to` is permissive (letters / digits / spaces / hyphens / apostrophes /
# periods) so trailing date phrases like "this Friday" or "tomorrow" land
# inside the `to` capture, where `_split_trailing_date` peels them off
# afterwards. The `from` group still requires Capitalized words so we
# don't match random sentences that happen to contain "X to Y".
_ROUTE_RE_BARE = re.compile(
    r"^(?:[A-Za-zÀ-ÿ\-'\s]*?\b)??(?P<from>[A-Z][A-Za-zÀ-ÿ\-']+(?:\s+[A-Z][A-Za-zÀ-ÿ\-']+)*)"
    r"\s+to\s+(?P<to>[A-Za-zÀ-ÿ\d\-'\.\s]+?)"
    r"(?:\s+(?:on|for|at)\s+(?P<date>.+?))?\s*\??\s*$"
)


# Time-of-day modifiers users glue onto the destination ("Paris to Lyon
# morning", "to Lyon tomorrow evening"). The fast-path doesn't act on
# time-of-day — the underlying MCP tools return whole-day results — so
# we discard the token. Peeling happens BEFORE date detection so
# "Lyon tomorrow morning" reduces to "Lyon tomorrow" → ("Lyon", "tomorrow").
_TIME_OF_DAY_TOKENS = {
    # English
    "morning", "afternoon", "evening", "night", "noon", "midnight",
    # French — both accented and unaccented spellings, hyphenated forms
    "matin", "matinée", "matinee", "après-midi", "apres-midi", "aprem",
    "soir", "soirée", "soiree", "nuit", "midi", "minuit",
}


def _peel_trailing_time_of_day(text: str) -> str:
    """Strip a trailing time-of-day word from `text`, if any.

    Returns text unchanged if the last token isn't a recognised
    time-of-day modifier. Only peels ONE token — "Paris to Lyon morning
    evening" is nonsensical, we don't try to recover.
    """
    parts = text.split()
    if parts and parts[-1].lower() in _TIME_OF_DAY_TOKENS:
        return " ".join(parts[:-1]).strip()
    return text


def _split_trailing_date(text: str, today: _date) -> tuple[str, str]:
    """Peel a trailing date phrase off `text`.

    Users often write "Paris to Lyon tomorrow" / "Paris to Lyon next
    Monday" / "Paris to Lyon 2026-05-25" without an "on"/"for"/"at"
    separator. Our `_ROUTE_RE` regex doesn't capture those date phrases,
    so they end up glued onto the `to` city ("Lyon tomorrow").

    This helper tries progressively shorter suffixes (longest first, to
    prefer "next Monday" over the bare "Monday") and returns
    (city_without_date, date_phrase) once `parse_date` accepts one.

    Returns (text, "") unchanged if no trailing date phrase is found.
    """
    parts = text.split()
    if not parts:
        return text, ""
    # Try suffix lengths from longest to shortest (max 4 words —
    # "in 3 days" / "next Monday" / "may 25 2026" all fit in 3).
    for n in range(min(4, len(parts)), 0, -1):
        candidate = " ".join(parts[-n:])
        parsed = parse_date(candidate, today=today)
        if parsed is not None and parsed >= today:
            remaining = " ".join(parts[:-n]).strip()
            if remaining:
                return remaining, candidate

    # Typo recovery: trailing single word might be a misspelled date
    # ("tomorrw" → "tomorrow", "wednsday" → "wednesday"). If we can
    # confidently auto-correct it, peel + return the corrected form.
    if len(parts) >= 2:
        corrected = _correct_date_typo(parts[-1])
        if corrected:
            # "next mondy" / "this mondy" — also peel the modifier word
            if len(parts) >= 3 and parts[-2].lower() in ("next", "this", "coming"):
                combined = f"{parts[-2].lower()} {corrected}"
                if parse_date(combined, today=today) is not None:
                    remaining = " ".join(parts[:-2]).strip()
                    return remaining, combined
            # plain "tomorrw" / "wednsday" — peel just the typo
            if parse_date(corrected, today=today) is not None:
                remaining = " ".join(parts[:-1]).strip()
                return remaining, corrected

    return text, ""


# Date-anywhere extractor: catches "on May 20", "for tomorrow", "at 2026-05-25"
# appearing BEFORE "from X to Y", which the route regex misses entirely.
# Stops at "from"/"to"/sentence boundaries so it doesn't swallow the route.
_DATE_ANYWHERE_RE = re.compile(
    r"\b(?:on|at|for)\s+"
    r"(?P<date>(?:next|this|coming|in)\s+\w+(?:\s+\w+)?|\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}\s+[A-Za-zÀ-ÿ]+(?:\s+\d{4})?|[A-Za-zÀ-ÿ]+\s+\d{1,2}(?:\s+\d{4})?"
    r"|tomorrow|today|tonight)\b",
    re.IGNORECASE,
)

# Noise words that signal we captured natural-language modifiers, not a
# city — when these end up inside the to_city the parse is unreliable.
_TO_NOISE_TOKENS = {
    "which", "what", "where", "when", "why", "how",
    "best", "cheapest", "fastest", "quickest", "shortest",
    "please", "thanks", "thank",
}


def _shrink_to_known_city(to_city: str, max_drops: int = 3) -> str:
    """Trim trailing junk off `to_city` by validating prefixes against
    `_iata`.

    The regex captures everything after "to " until the end of the
    string, which often pulls in noise the date/time peelers don't
    recognise ("Lyon foo", "Lyon next week", "Newyork demain" if
    `demain` isn't in the date vocabulary). This helper progressively
    drops trailing words and returns the LONGEST prefix that has a
    known IATA code.

    `_iata` consults the static dict first (sub-microsecond), then
    falls back to Duffel `/places/suggestions` (cached). If nothing
    resolves, returns the input unchanged so the caller can decide.

    Bounded by `max_drops` to cap the number of Duffel calls per query.
    """
    parts = to_city.split()
    if len(parts) <= 1:
        return to_city
    if _iata(to_city):
        return to_city
    for n in range(1, min(max_drops, len(parts) - 1) + 1):
        candidate = " ".join(parts[:-n])
        if _iata(candidate):
            return candidate
    return to_city


def parse_query(text: str) -> Optional[dict]:
    """Extract (mode, from_city, to_city, date) from a free-text query.

    Returns dict or None if the query doesn't look like an O/D travel
    request. The caller treats None as "fall back to LLM".
    """
    s = text.strip()
    if not s:
        return None
    today = _date.today()

    # ---- pre-pass: extract "on DATE" / "for DATE" appearing anywhere ----
    # (handles "in the morning on May 20 from Paris to Lyon" where the
    # date precedes the route). We peel it out of `s` so the route regex
    # sees a cleaner string.
    pre_date_phrase = ""
    pre_match = _DATE_ANYWHERE_RE.search(s)
    if pre_match and parse_date(pre_match.group("date"), today=today) is not None:
        pre_date_phrase = pre_match.group("date")
        s = (s[:pre_match.start()] + " " + s[pre_match.end():]).strip()
        s = re.sub(r"\s{2,}", " ", s)

    # ---- main: match "from X to Y" route ----
    m = _ROUTE_RE.search(s)
    if not m:
        m = _ROUTE_RE_BARE.search(s)
    if not m:
        return None

    from_city = m.group("from").strip()
    to_city = m.group("to").strip()
    date_phrase = (m.group("date") or "").strip() or pre_date_phrase

    # ---- post-clean from_city / to_city ----
    from_city = re.sub(r"^(?:the\s+)", "", from_city, flags=re.IGNORECASE)
    to_city = re.sub(r"^(?:the\s+)", "", to_city, flags=re.IGNORECASE)

    # Truncate to_city at sentence-ending punctuation, then strip
    # remaining trailing punctuation. Handles "Lyon. Which is the best",
    # "Lyon?", "Lyon!", "Lyon, please".
    to_city = re.split(r"[.?!,;]", to_city, maxsplit=1)[0].strip()
    to_city = re.sub(r"[.?!,;:]+$", "", to_city).strip()

    if not to_city:
        return None

    # ---- strip trailing time-of-day modifier ("Lyon morning" → "Lyon").
    # The fast-path doesn't use time-of-day; doing this BEFORE the date
    # peel also lets "Lyon tomorrow morning" reduce to "Lyon tomorrow".
    to_city = _peel_trailing_time_of_day(to_city)
    if not to_city:
        return None

    # ---- date: try trailing-date peel BEFORE sanity-checking word count,
    # so "Lille Europe next Tuesday" → to="Lille Europe" + date stays in.
    if not date_phrase:
        new_to, trailing = _split_trailing_date(to_city, today)
        if trailing:
            to_city = new_to
            date_phrase = trailing

    # ---- shrink trailing junk against IATA lookup ("Lyon foo" → "Lyon").
    # This catches any unrecognised trailing word the date/time peelers
    # missed. If the full string already resolves (e.g. "Lyon
    # Saint-Exupery" via Duffel), it's left alone.
    to_city = _shrink_to_known_city(to_city)

    # If to_city still contains obvious noise words, the parse is shaky —
    # let the LLM handle the question.
    to_lower = to_city.lower()
    if any(re.search(rf"\b{w}\b", to_lower) for w in _TO_NOISE_TOKENS):
        return None

    # Sanity check: cities are rarely > 3 words. "Lille Europe", "La
    # Rochelle", "Aix en Provence" all fit. Anything longer suggests we
    # absorbed extra natural-language text.
    if len(to_city.split()) > 3:
        return None

    parsed_date = parse_date(date_phrase, today=today)
    if parsed_date is None:
        return None  # unrecognized date phrase → punt to LLM
    if parsed_date < today:
        return None  # past date → punt to LLM with rejection

    return {
        "mode":  _detect_mode(text),
        "from":  from_city,
        "to":    to_city,
        "date":  parsed_date,
    }


# ---------- mode handlers (call MCP tools directly) ----------

def _iata(city: str) -> Optional[str]:
    """Resolve a city name to an IATA code.

    Two-tier lookup:
      1. Static dict (sub-microsecond, ~33 European cities).
      2. Duffel `/places/suggestions` over plain HTTPS, cached per
         process. Adds ~200 ms on the first lookup of an unknown city,
         then free for repeats.

    Returns None if both tiers miss — caller falls back to LLM.
    """
    key = city.lower().strip()
    if not key:
        return None
    if key in IATA:
        return IATA[key]
    return _iata_from_duffel(key)


@functools.lru_cache(maxsize=512)
def _iata_from_duffel(city: str) -> Optional[str]:
    """Live IATA lookup via Duffel `/places/suggestions`.

    Sync `httpx` call (not the async MCP subprocess) — keeps the
    fast-path sync and avoids depending on the flights-mcp subprocess
    being warm. Returns None on any failure (no key, network error,
    no matches) so the caller punts to the LLM path, same as if the
    static dict had missed.
    """
    token = os.environ.get("DUFFEL_API_KEY_LIVE")
    if not token:
        return None
    try:
        import httpx
    except ImportError:
        return None
    try:
        resp = httpx.get(
            "https://api.duffel.com/places/suggestions",
            headers={
                "Accept": "application/json",
                "Duffel-Version": "v2",
                "Authorization": f"Bearer {token}",
            },
            params={"query": city},
            timeout=8.0,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
    except Exception:
        return None

    # Prefer actual airports; fall back to city-level entries whose
    # iata_city_code Duffel also accepts as a search_flights argument.
    for p in data:
        if p.get("type") == "airport" and p.get("iata_code"):
            return p["iata_code"]
    for p in data:
        if p.get("iata_code"):
            return p["iata_code"]
    return None


def _get_tool(name: str):
    """Lazy lookup so importing skills.py doesn't trigger MCP loading."""
    from MCP.Tools import TOOLS
    for t in TOOLS:
        if t.name == name:
            return t
    return None


def run_train(from_city: str, to_city: str, date: _date) -> str:
    tool = _get_tool("plan_train_journey")
    if tool is None:
        return "[skill error: plan_train_journey tool not loaded]"
    return tool.invoke({
        "from_city": from_city,
        "to_city": to_city,
        "departure_date": date.isoformat(),
    })


def run_flight(from_city: str, to_city: str, date: _date) -> str:
    origin = _iata(from_city)
    destination = _iata(to_city)
    if not origin:
        return f"[skill: no IATA code known for {from_city!r}; falling back to LLM]"
    if not destination:
        return f"[skill: no IATA code known for {to_city!r}; falling back to LLM]"
    tool = _get_tool("search_flights")
    if tool is None:
        return "[skill error: search_flights tool not loaded]"
    return tool.invoke({
        "type": "one_way",
        "origin": origin,
        "destination": destination,
        "departure_date": date.isoformat(),
    })


def run_bus(from_city: str, to_city: str, date: _date) -> str:
    """Resolve location IDs sequentially (search_trips depends on them),
    then call search_trips."""
    locate = _get_tool("search_locations")
    trips = _get_tool("search_trips")
    if locate is None or trips is None:
        return "[skill error: FlixBus tools not loaded]"
    import json

    def _pick_id(raw: str, city: str) -> Optional[str]:
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, list) or not data:
            return None

        # Multi-stage filter — relax progressively until we find something.
        city_lc = city.lower()

        def _not_airport(r):
            return "airport" not in (r.get("name") or "").lower()

        # Tier 1: non-airport stop where city matches
        tier1 = [r for r in data if _not_airport(r)
                 and city_lc in (r.get("city") or "").lower()]
        # Tier 2: any stop where city matches (allows train stations)
        tier2 = [r for r in data if city_lc in (r.get("city") or "").lower()]
        # Tier 3: non-airport stop, any city (FlixBus returns near-matches)
        tier3 = [r for r in data if _not_airport(r)]
        # Tier 4: anything FlixBus gave us
        candidates = tier1 or tier2 or tier3 or list(data)

        candidates.sort(key=lambda r: -(r.get("importance") or 0))
        return candidates[0].get("id") if candidates else None

    paris_raw = locate.invoke({"query": from_city})
    dest_raw  = locate.invoke({"query": to_city})
    from_id = _pick_id(paris_raw, from_city)
    to_id   = _pick_id(dest_raw,  to_city)
    if not from_id or not to_id:
        return (f"[skill: FlixBus didn't return resolvable stops for "
                f"{from_city} → {to_city}; falling back to LLM]")
    return trips.invoke({
        "from_id": from_id,
        "to_id": to_id,
        "date": date.isoformat(),
        "adult": 1,
    })


def run_plan(from_city: str, to_city: str, date: _date) -> str:
    """Fire all three modes in parallel via a thread pool."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            "flight": pool.submit(run_flight, from_city, to_city, date),
            "train":  pool.submit(run_train,  from_city, to_city, date),
            "bus":    pool.submit(run_bus,    from_city, to_city, date),
        }
        results: dict[str, str] = {}
        for mode, fut in futures.items():
            try:
                results[mode] = fut.result(timeout=120)
            except Exception as exc:
                results[mode] = f"[skill error in {mode}: {type(exc).__name__}: {exc}]"

    parts = [
        f"### ✈ Flights\n{results['flight']}",
        f"### 🚆 Trains\n{results['train']}",
        f"### 🚌 Buses\n{results['bus']}",
    ]
    return "\n\n".join(parts)


# ---------- public entry point ----------

def handle(text: str) -> Optional[str]:
    """Try to answer the query without invoking the LLM.

    Returns the formatted reply on success, or None if the query doesn't
    match a known shape (caller should fall back to the LLM agent).
    """
    parsed = parse_query(text)
    if parsed is None:
        return None

    mode = parsed["mode"]
    from_city = parsed["from"]
    to_city = parsed["to"]
    date = parsed["date"]

    header = f"[skill: {mode}]  {from_city} → {to_city} on {date.isoformat()}\n"

    # Each branch is defensively wrapped: if the MCP tool raises (e.g.
    # Duffel returns HTTP 422, FlixBus times out, SNCF rejects a date),
    # we display the error in-band rather than bubbling it to the
    # caller, who would fall back to the slower LLM path.
    def _safe(callable_, label: str) -> str:
        try:
            return callable_()
        except Exception as exc:
            return f"[skill error in {label}: {type(exc).__name__}: {str(exc)[:200]}]"

    if mode == "train":
        body = f"### 🚆 Trains\n{_safe(lambda: run_train(from_city, to_city, date), 'train')}"
    elif mode == "flight":
        flight = _safe(lambda: run_flight(from_city, to_city, date), "flight")
        # If flight failed because of no IATA (controlled return), punt to LLM
        if flight.startswith("[skill: no IATA"):
            return None
        body = f"### ✈ Flights\n{flight}"
    elif mode == "bus":
        bus = _safe(lambda: run_bus(from_city, to_city, date), "bus")
        if bus.startswith("[skill: FlixBus didn't"):
            return None
        body = f"### 🚌 Buses\n{bus}"
    elif mode == "plan":
        body = run_plan(from_city, to_city, date)   # already wraps each mode
    else:
        return None  # unknown mode

    return header + body
