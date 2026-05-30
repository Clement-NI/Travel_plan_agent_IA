"""Structured long-term preferences for the travel agent.

This is the KEY/VALUE half of long-term memory — for stable user
preferences with a clear identifier (home_airport=CDG, preferred_class=
economy). For free-text memories ("I loved Lisbon's trams"), see
`rag.py` — it does semantic search via ChromaDB + Voyage embeddings.

The split in one sentence:
    memory.py (this) → exact lookup by key, injected into the system
                       prompt as implicit defaults.
    rag.py            → similarity search over free text, queried on
                        demand via the `recall` tool.

Tools exposed to the LLM here:
    set_preference(key, value)   → save
    get_preference(key="")       → look up, or list all if empty
    delete_preference(key)       → remove

Storage:
    ~/.travel_agent/memory.json   (override via TRAVEL_AGENT_MEMORY)

Writes are serialized by a threading.Lock and use the tempfile +
atomic-rename pattern, so a Streamlit app reloading mid-write can't
corrupt the file.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import Lock
from typing import Any

from langchain_core.tools import tool


# ---------- storage primitives ----------

def _memory_path() -> Path:
    """Resolve the JSON file path. Re-read env each call so tests can
    point it at a temp dir via `os.environ['TRAVEL_AGENT_MEMORY']`."""
    return Path(os.environ.get(
        "TRAVEL_AGENT_MEMORY",
        str(Path.home() / ".travel_agent" / "memory.json"),
    ))


_lock = Lock()


def load_memory() -> dict[str, Any]:
    """Read the JSON file into a dict. Empty/missing/corrupt → {}.

    Never raises — long-term memory is a nice-to-have, never a
    blocker. A corrupt file just looks empty; next write replaces it.
    """
    p = _memory_path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_memory(data: dict[str, Any]) -> None:
    """Atomically write the full dict to disk.

    Tempfile + rename so a partial write can't corrupt the file. The
    threading.Lock at the call sites serializes concurrent writers
    (Streamlit reruns, chat.py background turns, etc.).
    """
    p = _memory_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    # NamedTemporaryFile in the same dir → atomic os.replace within the
    # same filesystem on POSIX, MoveFileEx on Windows.
    fd, tmp_path = tempfile.mkstemp(prefix=".memory-", suffix=".json", dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=True)
        os.replace(tmp_path, p)
    except Exception:
        # If replace failed, clean up the tempfile so we don't litter.
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


# ---------- LLM-facing tools ----------

@tool
def set_preference(key: str, value: str) -> str:
    """Save a STRUCTURED preference about the user. Persists across sessions.

    Use ONLY for stable preferences with a clear key. Examples:
      home_airport, home_city, preferred_airlines, avoid_airlines,
      preferred_class, prefers_direct, passenger_count, mobility_needs,
      dietary, language, currency, budget_per_trip

    These are injected into the system prompt on every agent boot, so
    the model treats them as implicit defaults — no get_preference
    call needed.

    For FREE-TEXT memories ("the user loved Lisbon's trams", "they
    mentioned a bad experience at CDG"), use `remember` instead — that
    one goes into the RAG and is semantically searchable.

    Args:
        key: short snake_case identifier (e.g. "home_airport")
        value: the value as a string (JSON is fine for lists/objects)

    Returns:
        Confirmation string.
    """
    key = key.strip()
    if not key:
        return "Error: key cannot be empty."
    with _lock:
        data = load_memory()
        data[key] = value
        save_memory(data)
    return f"Saved preference {key} = {value!r}."


@tool
def get_preference(key: str = "") -> str:
    """Look up a saved preference, or list all if `key` is empty.

    For free-text memories (semantic search), use `recall` instead.

    Args:
        key: identifier to look up. Empty / omitted = list everything.

    Returns:
        The value, a listing, or "(no preference)" if nothing matches.
    """
    data = load_memory()
    if not key:
        if not data:
            return "(no saved preferences yet — use `set_preference` to save one)"
        return "\n".join(f"{k} = {v!r}" for k, v in sorted(data.items()))
    if key not in data:
        return f"(no preference for {key!r})"
    return f"{key} = {data[key]!r}"


@tool
def delete_preference(key: str) -> str:
    """Delete a saved preference.

    Args:
        key: identifier to remove.

    Returns:
        Confirmation, or "(nothing to delete)" if it wasn't there.
    """
    key = key.strip()
    with _lock:
        data = load_memory()
        if key not in data:
            return f"(no preference to delete for {key!r})"
        del data[key]
        save_memory(data)
    return f"Deleted preference {key!r}."


# ---------- prompt-injection helper ----------

def memory_block_for_system_prompt() -> str:
    """Render saved preferences as a suffix to append to the system prompt.

    Empty → empty string (no prompt bloat). Non-empty → a "KNOWN USER
    PREFERENCES" header so the LLM treats them as defaults without
    having to call `get_preference` first.

    Called once at agent build time. Updates the user makes during a
    session via `set_preference` won't be re-injected until the next
    process restart, but `get_preference` works mid-session.
    """
    data = load_memory()
    if not data:
        return ""
    lines = ["", "KNOWN USER PREFERENCES (persisted, treat as defaults):"]
    for k, v in sorted(data.items()):
        lines.append(f"  • {k}: {v}")
    lines.append(
        "If the user contradicts one, honor the new value and call "
        "`set_preference` to update."
    )
    return "\n".join(lines) + "\n"
