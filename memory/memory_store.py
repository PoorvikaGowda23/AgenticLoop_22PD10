"""Milestone 2: SQLite-backed persistent memory store for the jargon-simplification agent.

Stores term definitions and analogies across loop sessions so that:
  - Terms already looked up in a previous run are recalled instantly (no LLM call needed).
  - perceive() can consult recall_all() to bulk-skip already-known terms.
  - The session glossary is persisted across restarts.

Schema
------
Table: term_memory
  session_id            TEXT     - logical session identifier (e.g. UUID or timestamp string)
  term                  TEXT     - the jargon term (stored lowercase-normalised)
  definition            TEXT     - plain-English definition
  analogy               TEXT     - optional real-world analogy (empty string if not generated)
  iteration_first_seen  INTEGER  - loop iteration index when the term was first resolved
  created_at            TEXT     - ISO-8601 timestamp (UTC) of the insert/last update

Primary key is (session_id, term) - enforced via INSERT OR REPLACE so updating a known
term never creates a duplicate row.
"""

import sqlite3
from datetime import datetime, timezone
from typing import Optional


class MemoryStore:
    """SQLite-backed memory store for persisting jargon term definitions.

    Usage
    -----
    >>> store = MemoryStore("memory/agent_memory.db")
    >>> store.save("session-001", "api", "An API is ...", "", 0)
    >>> store.recall("session-001", "api")
    {"definition": "An API is ...", "analogy": "", "iteration_first_seen": 0}
    >>> store.recall_all("session-001")
    {"api": {"definition": "An API is ...", "analogy": "", "iteration_first_seen": 0}}
    >>> store.clear("session-001")
    """

    _CREATE_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS term_memory (
            session_id            TEXT    NOT NULL,
            term                  TEXT    NOT NULL,
            definition            TEXT    NOT NULL DEFAULT '',
            analogy               TEXT    NOT NULL DEFAULT '',
            iteration_first_seen  INTEGER NOT NULL DEFAULT 0,
            created_at            TEXT    NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (session_id, term)
        );
    """

    def __init__(self, db_path: str = "memory.db") -> None:
        """Initialise the MemoryStore, creating the database file and table if needed.

        Args:
            db_path: Filesystem path for the SQLite database file.
                     Defaults to "memory.db" in the current working directory.
                     Pass ":memory:" for an ephemeral in-process database (useful in tests).
        """
        self.db_path: str = db_path
        self._conn: sqlite3.Connection = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row   # enables column-name access on rows
        self._conn.execute("PRAGMA journal_mode=WAL;")  # better write concurrency
        self._conn.execute(self._CREATE_TABLE_SQL)
        self._conn.commit()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save(
        self,
        session_id: str,
        term: str,
        definition: str,
        analogy: str,
        iteration: int,
    ) -> None:
        """Persist a term definition for a session.

        If a row for (session_id, term) already exists it is replaced
        (definition, analogy, iteration_first_seen and created_at are all updated).

        Args:
            session_id: Logical session identifier (e.g. a run timestamp or UUID).
            term: The technical term (stored lowercase-normalised internally).
            definition: Plain-English definition string.
            analogy: Optional real-world analogy string. Pass "" if not available.
            iteration: Loop iteration index when the term was first resolved.
        """
        normalised_term = term.strip().lower()
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT OR REPLACE INTO term_memory
                (session_id, term, definition, analogy, iteration_first_seen, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (session_id, normalised_term, definition, analogy, iteration, now),
        )
        self._conn.commit()

    def recall(self, session_id: str, term: str) -> Optional[dict]:
        """Retrieve a single term stored data for a given session.

        Args:
            session_id: Logical session identifier.
            term: The technical term to look up (case-insensitive).

        Returns:
            A dictionary {"definition": str, "analogy": str, "iteration_first_seen": int}
            if a record is found, otherwise None.
        """
        normalised_term = term.strip().lower()
        cursor = self._conn.execute(
            """
            SELECT definition, analogy, iteration_first_seen
            FROM   term_memory
            WHERE  session_id = ? AND term = ?
            """,
            (session_id, normalised_term),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return {
            "definition": row["definition"],
            "analogy": row["analogy"],
            "iteration_first_seen": row["iteration_first_seen"],
        }

    def recall_all(self, session_id: str) -> dict[str, dict]:
        """Retrieve all remembered terms for a session in one query.

        Intended for use in perceive() so that all already-known terms
        can be bulk-filtered without issuing N separate recall() calls.

        Args:
            session_id: Logical session identifier.

        Returns:
            A dictionary mapping each term to its stored data:
                {
                    "api":     {"definition": "...", "analogy": "...", "iteration_first_seen": 0},
                    "latency": {"definition": "...", "analogy": "...", "iteration_first_seen": 1},
                }
            Returns an empty dict {} if no terms are stored for this session.
        """
        cursor = self._conn.execute(
            """
            SELECT term, definition, analogy, iteration_first_seen
            FROM   term_memory
            WHERE  session_id = ?
            ORDER  BY iteration_first_seen ASC
            """,
            (session_id,),
        )
        rows = cursor.fetchall()
        return {
            row["term"]: {
                "definition": row["definition"],
                "analogy": row["analogy"],
                "iteration_first_seen": row["iteration_first_seen"],
            }
            for row in rows
        }

    def clear(self, session_id: str) -> None:
        """Delete all stored terms for a given session.

        Args:
            session_id: Logical session identifier whose data should be wiped.
        """
        self._conn.execute(
            "DELETE FROM term_memory WHERE session_id = ?",
            (session_id,),
        )
        self._conn.commit()

    def search(self, session_id: str, query: str) -> list[dict]:
        """Recall relevant stored entries whose term, definition, or analogy
        contains the query string (case-insensitive substring match).

        This is the "recall relevant context given a query" operation.
        Results are ranked so that matches in the term name appear before
        matches found only in the definition/analogy body.

        Args:
            session_id: Logical session identifier to search within.
            query: Free-text keyword or phrase to search for.
                   Examples: "network", "delay", "storage", "API"

        Returns:
            A list of matching entry dicts, ordered by relevance (term-name
            matches first, then body matches), each with keys:
                {
                    "term": str,
                    "definition": str,
                    "analogy": str,
                    "iteration_first_seen": int,
                    "match_in": "term" | "definition" | "analogy"
                }
            Returns an empty list [] if no matches are found.
        """
        if not query or not query.strip():
            return []

        q = query.strip().lower()

        cursor = self._conn.execute(
            """
            SELECT term, definition, analogy, iteration_first_seen
            FROM   term_memory
            WHERE  session_id = ?
            ORDER  BY iteration_first_seen ASC
            """,
            (session_id,),
        )
        rows = cursor.fetchall()

        # Score each row: term-name match = rank 0 (highest), body match = rank 1
        results: list[dict] = []
        for row in rows:
            term       = row["term"]
            definition = row["definition"]
            analogy    = row["analogy"]
            iteration  = row["iteration_first_seen"]

            matched_in = None
            rank       = 99

            if q in term.lower():
                matched_in, rank = "term", 0
            elif q in definition.lower():
                matched_in, rank = "definition", 1
            elif q in analogy.lower():
                matched_in, rank = "analogy", 2

            if matched_in:
                results.append({
                    "term":                 term,
                    "definition":           definition,
                    "analogy":              analogy,
                    "iteration_first_seen": iteration,
                    "match_in":             matched_in,
                    "_rank":                rank,       # internal sort key
                })

        # Sort by rank (term matches first), then alphabetically within rank
        results.sort(key=lambda r: (r.pop("_rank"), r["term"]))
        return results

    def close(self) -> None:
        """Close the underlying SQLite connection explicitly.

        Connections are also closed when the object is garbage-collected,
        but calling this ensures deterministic teardown in long-running processes.
        """
        self._conn.close()

    def __repr__(self) -> str:
        return f"MemoryStore(db_path={self.db_path!r})"


# ---------------------------------------------------------------------------
# Module-level factory — shared instance pattern
# ---------------------------------------------------------------------------

_store_instances: dict[str, "MemoryStore"] = {}


def get_memory_store(db_path: str = "memory.db") -> "MemoryStore":
    """Return a shared MemoryStore instance for the given db_path.

    Uses a module-level cache so that perceive(), reflect(), and any other
    agent step that imports this function all share the same SQLite connection
    rather than each opening their own.

    Args:
        db_path: Filesystem path for the SQLite database file.
                 Defaults to ``"memory.db"`` next to the working directory.
                 Pass ``":memory:"`` for an ephemeral in-process database.

    Returns:
        A MemoryStore instance (new or previously cached for this db_path).
    """
    if db_path not in _store_instances:
        _store_instances[db_path] = MemoryStore(db_path)
    return _store_instances[db_path]


# ---------------------------------------------------------------------------
# Smoke test - run with: python memory/memory_store.py
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== MemoryStore Smoke Test ===\n")

    # Use in-process ephemeral DB so no file is written during the test
    store = MemoryStore(":memory:")
    SESSION = "smoke-test-session"

    # 1. Save two fake terms
    store.save(SESSION, "API", "An API lets apps talk to each other.", "Like a waiter taking orders.", 0)
    store.save(SESSION, "Latency", "The delay before data arrives.", "", 1)
    print("[1] Saved 'API' and 'Latency'.")

    # 2. recall() individual terms (tests case-insensitive normalisation)
    api_result = store.recall(SESSION, "api")
    assert api_result is not None, "FAIL: api should be recalled"
    assert api_result["definition"] == "An API lets apps talk to each other."
    assert api_result["iteration_first_seen"] == 0
    print(f"[2] recall('api')         -> {api_result}")

    latency_result = store.recall(SESSION, "Latency")
    assert latency_result is not None, "FAIL: latency should be recalled"
    assert latency_result["analogy"] == ""
    print(f"[2] recall('Latency')     -> {latency_result}")

    # 3. recall_all() returns both terms in one query
    all_terms = store.recall_all(SESSION)
    assert len(all_terms) == 2, f"FAIL: expected 2 terms, got {len(all_terms)}"
    assert "api" in all_terms and "latency" in all_terms
    print(f"[3] recall_all()          -> {list(all_terms.keys())} (2 terms)")

    # 4. INSERT OR REPLACE - update existing term without duplication
    store.save(SESSION, "API", "Updated API definition.", "New analogy.", 0)
    all_after_update = store.recall_all(SESSION)
    assert len(all_after_update) == 2, "FAIL: update should not create a duplicate row"
    assert all_after_update["api"]["definition"] == "Updated API definition."
    print(f"[4] After INSERT OR REPLACE -> still {len(all_after_update)} rows (no duplicate). OK.")

    # 5. clear() removes all rows for the session
    store.clear(SESSION)
    cleared = store.recall_all(SESSION)
    assert cleared == {}, f"FAIL: expected empty dict after clear(), got {cleared}"
    print(f"[5] After clear()         -> recall_all() = {{}} (empty). OK.")

    store.close()
    print("\n=== All assertions passed. MemoryStore is working correctly. ===")
