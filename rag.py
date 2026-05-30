"""Free-text long-term memory backed by ChromaDB + Voyage AI.

Companion to `memory.py`. They split long-term memory along the
"structured vs free-text" axis:

  memory.py    → key/value preferences (home_airport=CDG). Injected
                 into the system prompt as implicit defaults.
  rag.py (this) → free-text memories, queried on demand via semantic
                  search. "I loved Lisbon's trams" / "bad experience
                  at CDG terminal 2E" — anything without a single key.

Storage:
    ~/.travel_agent/rag/                ChromaDB persistent dir
    (override via TRAVEL_AGENT_RAG env var)

Embeddings:
    Voyage AI `voyage-3-lite` — free tier (200M tokens/month).
    Requires VOYAGE_API_KEY in environment. Get one at
    https://voyageai.com — no model download, no offline weights.

Tools exposed to the LLM:
    remember(text)              → save a free-text memory
    recall(query, k=5)          → top-k similarity search
    forget(memory_id)           → delete by id

Behaviour without VOYAGE_API_KEY:
    Each tool returns a clear "set VOYAGE_API_KEY" error instead of
    crashing the agent at startup. The structured memory.py side keeps
    working — the agent just can't use the semantic layer until the key
    is set.
"""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Any

from langchain_core.tools import tool


# ---------- config ----------

_DEFAULT_DB_PATH = Path(os.environ.get(
    "TRAVEL_AGENT_RAG",
    str(Path.home() / ".travel_agent" / "rag"),
))
_COLLECTION_NAME = "memories"
_EMBED_MODEL = "voyage-3-lite"


# ---------- lazy singleton ----------
# We avoid touching chromadb / voyageai at import time so the agent
# still starts cleanly when those packages aren't installed yet, or
# when VOYAGE_API_KEY is missing. Each tool resolves the collection
# on first call.

_collection: Any = None
_collection_lock = threading.Lock()
_init_error: Exception | None = None


class _VoyageEmbedder:
    """Chroma-compatible embedding function wrapping the Voyage SDK.

    Chroma's protocol evolved across versions:
      • 0.4.x uses `__call__(input)` for both indexing and querying
      • 1.5.x adds `embed_documents(input)` and `embed_query(input)`
        (called separately for `add` vs `query`) — and falls back to
        `__call__` only for `add`. So we implement all three.

    Voyage's `embed()` API accepts an optional `input_type` of
    "document" or "query" — small precision boost for asymmetric
    retrieval. We use it where we know the side.
    """

    def __init__(self, api_key: str, model: str = _EMBED_MODEL):
        import voyageai  # lazy: only required when RAG is actually used
        self._client = voyageai.Client(api_key=api_key)
        self._model = model

    def _embed(self, texts: list[str], input_type: str | None) -> list[list[float]]:
        if isinstance(texts, str):
            texts = [texts]
        kwargs: dict = {"model": self._model}
        if input_type:
            kwargs["input_type"] = input_type
        return self._client.embed(texts, **kwargs).embeddings

    # Chroma 0.4.x / "add" path
    def __call__(self, input):  # noqa: A002 — chromadb's parameter name
        return self._embed(input, input_type="document")

    # Chroma 1.5+ explicit methods
    def embed_documents(self, input):  # noqa: A002
        return self._embed(input, input_type="document")

    def embed_query(self, input):  # noqa: A002
        return self._embed(input, input_type="query")

    # Chroma 0.5+ caches embedding functions by name; ours is stable per
    # model so different runs reuse the same collection metadata.
    def name(self) -> str:
        return f"voyage-{self._model}"


def _get_collection():
    """Return the Chroma collection, initialising on first call.

    Cached at module level after the first successful build. Raises a
    clear RuntimeError if VOYAGE_API_KEY isn't set or the dependencies
    aren't installed — the @tool wrappers catch this and return a
    user-readable message instead of crashing the agent.
    """
    global _collection, _init_error
    if _collection is not None:
        return _collection
    with _collection_lock:
        if _collection is not None:
            return _collection
        api_key = os.environ.get("VOYAGE_API_KEY")
        if not api_key:
            raise RuntimeError(
                "VOYAGE_API_KEY not set. Get a free key at "
                "https://voyageai.com (200M tokens/month free tier) "
                "and add it to .env (locally) or Streamlit secrets (Cloud)."
            )
        try:
            import chromadb
        except ImportError as exc:
            raise RuntimeError(
                "chromadb not installed. Run: pip install chromadb voyageai"
            ) from exc

        db_path = Path(os.environ.get("TRAVEL_AGENT_RAG", str(_DEFAULT_DB_PATH)))
        db_path.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(db_path))
        embed_fn = _VoyageEmbedder(api_key=api_key, model=_EMBED_MODEL)
        _collection = client.get_or_create_collection(
            name=_COLLECTION_NAME,
            embedding_function=embed_fn,
        )
        return _collection


def _stable_id(text: str) -> str:
    """Content-hash id so re-remembering the same text is idempotent
    (upsert overwrites instead of creating duplicate vectors)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------- LLM-facing tools ----------

@tool
def remember(text: str) -> str:
    """Save a FREE-TEXT memory about the user. Semantically searchable.

    Use for thoughts, opinions, past experiences, observations — anything
    without a single canonical key. Examples:
      • "User loved the trams in Lisbon, found the food spicy"
      • "Bad experience at CDG terminal 2E security in March 2026"
      • "Travels solo on business trips, with partner on holidays"
      • "Allergic to shellfish, mentioned it 2026-04-15"

    For STRUCTURED preferences with a clear key (home_airport, preferred_class),
    use `set_preference` instead — those auto-inject into every prompt.

    Args:
        text: the memory to save, as plain natural-language text.

    Returns:
        Confirmation with the assigned id (use it later for `forget`).
    """
    text = text.strip()
    if not text:
        return "Error: text cannot be empty."
    try:
        coll = _get_collection()
    except RuntimeError as exc:
        return f"RAG unavailable: {exc}"
    mem_id = _stable_id(text)
    coll.upsert(ids=[mem_id], documents=[text])
    preview = text[:80] + ("…" if len(text) > 80 else "")
    return f"Remembered [id={mem_id}]: {preview}"


@tool
def recall(query: str, k: int = 5) -> str:
    """Semantic search over the user's free-text memories.

    Returns the top-k most similar saved memories. Use when a question
    might benefit from past context: "what did the user mention about
    Lisbon?", "what are their dietary restrictions?", "any prior bad
    airport experiences?".

    For EXACT structured preferences (home_airport), use `get_preference`
    — it's instant and doesn't burn embedding API calls.

    Args:
        query: search query in natural language.
        k: how many top matches to return (default 5, max ~20).

    Returns:
        Numbered list "id | distance | text", or "(no matches)".
    """
    query = query.strip()
    if not query:
        return "Error: query cannot be empty."
    try:
        coll = _get_collection()
    except RuntimeError as exc:
        return f"RAG unavailable: {exc}"
    n = coll.count()
    if n == 0:
        return "(no free-text memories yet — use `remember` to save one)"
    k = max(1, min(k, n, 20))
    res = coll.query(query_texts=[query], n_results=k)
    docs = (res.get("documents") or [[]])[0]
    ids = (res.get("ids") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]
    if not docs:
        return f"(no matches for {query!r})"
    lines = []
    for i, (mid, dist, doc) in enumerate(zip(ids, distances, docs), 1):
        lines.append(f"{i}. [{mid} · dist={dist:.3f}] {doc}")
    return "\n".join(lines)


@tool
def forget(memory_id: str) -> str:
    """Delete a free-text memory by id (the id returned by `remember`/`recall`).

    To delete a STRUCTURED preference, use `delete_preference` instead.

    Args:
        memory_id: the 16-char hex id shown by `remember` / `recall`.

    Returns:
        Confirmation, or "(no memory with that id)".
    """
    memory_id = memory_id.strip()
    if not memory_id:
        return "Error: memory_id cannot be empty."
    try:
        coll = _get_collection()
    except RuntimeError as exc:
        return f"RAG unavailable: {exc}"
    existing = coll.get(ids=[memory_id])
    if not existing.get("ids"):
        return f"(no memory with id {memory_id!r})"
    coll.delete(ids=[memory_id])
    return f"Forgot memory {memory_id!r}."
