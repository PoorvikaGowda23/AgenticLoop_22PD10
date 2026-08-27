"""Tests for memory/memory_store.py — covers all write and read operations.

Run from the project root:
    pytest tests/test_memory_store.py -v
Or run standalone (no pytest needed):
    python tests/test_memory_store.py
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path when run directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory.memory_store import MemoryStore, get_memory_store


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_store() -> MemoryStore:
    """Always return a fresh in-memory (ephemeral) store — no files written."""
    return MemoryStore(":memory:")


SESS = "test-session"


# ---------------------------------------------------------------------------
# WRITE tests
# ---------------------------------------------------------------------------

def test_save_inserts_new_row():
    """save() inserts a new row that can be recalled."""
    store = make_store()
    store.save(SESS, "api", "An API lets apps communicate.", "", 0)
    result = store.recall(SESS, "api")
    assert result is not None, "Row should exist after save()"
    assert result["definition"] == "An API lets apps communicate."
    assert result["analogy"] == ""
    assert result["iteration_first_seen"] == 0
    print("[OK] test_save_inserts_new_row")


def test_save_with_analogy():
    """save() stores both definition and analogy correctly."""
    store = make_store()
    store.save(SESS, "cache", "Fast temp storage.", "Like a sticky note on your desk.", 1)
    result = store.recall(SESS, "cache")
    assert result is not None
    assert result["analogy"] == "Like a sticky note on your desk."
    assert result["iteration_first_seen"] == 1
    print("[OK] test_save_with_analogy")


def test_save_replace_no_duplicate():
    """INSERT OR REPLACE: saving the same (session, term) again updates — does not create a duplicate."""
    store = make_store()
    store.save(SESS, "latency", "Original definition.", "", 0)
    store.save(SESS, "latency", "Updated definition.", "Like waiting at a red light.", 0)

    all_terms = store.recall_all(SESS)
    # Still only 1 row for 'latency'
    assert len([k for k in all_terms if k == "latency"]) == 1, "Duplicate row created — INSERT OR REPLACE broken"
    assert all_terms["latency"]["definition"] == "Updated definition."
    assert all_terms["latency"]["analogy"] == "Like waiting at a red light."
    print("[OK] test_save_replace_no_duplicate")


def test_save_multiple_terms():
    """save() can store many terms under the same session independently."""
    store = make_store()
    terms = {
        "api":        "An API lets apps communicate.",
        "latency":    "Delay before data arrives.",
        "throughput": "Amount of data processed per second.",
        "cache":      "Fast temporary storage.",
        "endpoint":   "A URL where an API receives requests.",
    }
    for i, (term, defn) in enumerate(terms.items()):
        store.save(SESS, term, defn, "", i)

    all_terms = store.recall_all(SESS)
    assert len(all_terms) == 5, f"Expected 5 rows, got {len(all_terms)}"
    print("[OK] test_save_multiple_terms")


# ---------------------------------------------------------------------------
# READ tests
# ---------------------------------------------------------------------------

def test_recall_returns_none_for_missing_term():
    """recall() returns None when the term does not exist in the session."""
    store = make_store()
    result = store.recall(SESS, "nonexistent_term")
    assert result is None, f"Expected None, got {result}"
    print("[OK] test_recall_returns_none_for_missing_term")


def test_recall_is_case_insensitive():
    """recall() normalises term to lowercase — 'API', 'Api', 'api' all map to same row."""
    store = make_store()
    store.save(SESS, "API", "Stored uppercase.", "", 0)

    for variant in ("API", "Api", "api", "  api  "):
        result = store.recall(SESS, variant)
        assert result is not None, f"recall() returned None for variant '{variant}'"
        assert result["definition"] == "Stored uppercase."
    print("[OK] test_recall_is_case_insensitive")


def test_recall_all_returns_empty_dict_for_unknown_session():
    """recall_all() returns {} when session has no entries."""
    store = make_store()
    result = store.recall_all("no-such-session")
    assert result == {}, f"Expected empty dict, got {result}"
    print("[OK] test_recall_all_returns_empty_dict_for_unknown_session")


def test_recall_all_returns_all_terms():
    """recall_all() fetches every term stored under a session in one query."""
    store = make_store()
    store.save(SESS, "api",      "An API.",       "",          0)
    store.save(SESS, "latency",  "The delay.",    "",          0)
    store.save(SESS, "cache",    "Fast storage.", "Like RAM.", 1)

    all_terms = store.recall_all(SESS)
    assert set(all_terms.keys()) == {"api", "latency", "cache"}, f"Unexpected keys: {set(all_terms.keys())}"
    assert all_terms["cache"]["analogy"] == "Like RAM."
    print("[OK] test_recall_all_returns_all_terms")


def test_recall_all_ordered_by_iteration():
    """recall_all() returns terms ordered by iteration_first_seen ascending."""
    store = make_store()
    store.save(SESS, "endpoint",  "A URL.",       "", 3)
    store.save(SESS, "api",       "An API.",       "", 0)
    store.save(SESS, "latency",   "Delay.",        "", 1)

    all_terms = store.recall_all(SESS)
    keys = list(all_terms.keys())
    iterations = [all_terms[k]["iteration_first_seen"] for k in keys]
    assert iterations == sorted(iterations), f"Not sorted by iteration: {iterations}"
    print("[OK] test_recall_all_ordered_by_iteration")


def test_recall_isolated_between_sessions():
    """recall() never cross-contaminates data between different session_ids."""
    store = make_store()
    store.save("session-A", "api", "Session A definition.", "", 0)
    store.save("session-B", "api", "Session B definition.", "", 0)

    result_a = store.recall("session-A", "api")
    result_b = store.recall("session-B", "api")
    assert result_a["definition"] == "Session A definition."
    assert result_b["definition"] == "Session B definition."
    print("[OK] test_recall_isolated_between_sessions")


# ---------------------------------------------------------------------------
# CLEAR test
# ---------------------------------------------------------------------------

def test_clear_removes_only_target_session():
    """clear() deletes only the target session — other sessions are untouched."""
    store = make_store()
    store.save("session-A", "api", "Definition A.", "", 0)
    store.save("session-B", "api", "Definition B.", "", 0)

    store.clear("session-A")

    assert store.recall_all("session-A") == {}, "session-A should be empty after clear()"
    assert store.recall("session-B", "api") is not None, "session-B should be unaffected"
    print("[OK] test_clear_removes_only_target_session")


# ---------------------------------------------------------------------------
# FACTORY test
# ---------------------------------------------------------------------------

def test_get_memory_store_returns_same_instance():
    """get_memory_store() returns the cached instance — not a new object each call."""
    a = get_memory_store(":memory:")
    b = get_memory_store(":memory:")
    assert a is b, "get_memory_store() should return the same cached instance"
    print("[OK] test_get_memory_store_returns_same_instance")


# ---------------------------------------------------------------------------
# Perceive integration read test
# ---------------------------------------------------------------------------

def test_perceive_reads_memory_context():
    """End-to-end: perceive() reads recall_all() and populates state.memory_context correctly."""
    from agent.state import LoopState
    from agent.perceive import perceive

    store = make_store()
    # Pre-populate via the store directly (simulates a prior session)
    store.save(SESS, "api",     "An API lets apps communicate.", "",         0)
    store.save(SESS, "latency", "The delay before data arrives.", "",         0)
    store.save(SESS, "cache",   "Fast temporary storage.",        "Like RAM.", 1)

    # Patch get_memory_store to return our in-memory store
    import memory.memory_store as mm
    original = mm._store_instances.copy()
    mm._store_instances[mm.MemoryStore.__init__.__defaults__[0]] = store   # default db_path key
    mm._store_instances["memory.db"] = store  # key used by get_memory_store()

    state = LoopState(task="The API has high latency because the cache is bypassed.")
    state = perceive(state, session_id=SESS)
    log = state.history[-1]

    known = state.memory_context.get("_known_terms", [])
    hits  = log["memory_hits"]
    fresh = log["fresh_terms"]

    assert "api"     in known, f"'api' missing from _known_terms: {known}"
    assert "latency" in known, f"'latency' missing from _known_terms: {known}"
    assert "cache"   in known, f"'cache' missing from _known_terms: {known}"
    assert set(hits) == {"api", "latency", "cache"}, f"Unexpected memory_hits: {hits}"
    assert fresh == [], f"Expected no fresh_terms, got: {fresh}"

    # Restore
    mm._store_instances.update(original)
    print("[OK] test_perceive_reads_memory_context")


# ---------------------------------------------------------------------------
# SEARCH tests (recall relevant context given a query)
# ---------------------------------------------------------------------------

def test_search_matches_term_name():
    """search() finds entries whose term name contains the query."""
    store = make_store()
    store.save(SESS, "api",      "An API lets apps communicate.",  "",          0)
    store.save(SESS, "latency",  "The delay before data arrives.",  "",          0)
    store.save(SESS, "cache",    "Fast temporary storage.",         "Like RAM.", 1)

    results = store.search(SESS, "api")
    assert len(results) == 1, f"Expected 1 result, got {len(results)}"
    assert results[0]["term"] == "api"
    assert results[0]["match_in"] == "term"
    print("[OK] test_search_matches_term_name")


def test_search_matches_definition_body():
    """search() finds entries where query appears inside the definition text."""
    store = make_store()
    store.save(SESS, "latency",  "The delay before data arrives.",             "", 0)
    store.save(SESS, "cache",    "A high-speed storage layer for fast access.", "", 1)
    store.save(SESS, "endpoint", "A URL where the API receives requests.",      "", 2)

    # 'storage' appears in cache's definition body
    results = store.search(SESS, "storage")
    assert len(results) == 1, f"Expected 1 result for 'storage', got {len(results)}"
    assert results[0]["term"] == "cache"
    assert results[0]["match_in"] == "definition"
    print("[OK] test_search_matches_definition_body")


def test_search_matches_analogy_body():
    """search() finds entries where query appears inside the analogy text."""
    store = make_store()
    store.save(SESS, "cache",   "Fast temporary storage.", "Like a sticky note on your desk.", 0)
    store.save(SESS, "latency", "The delay before data.",  "Like waiting at traffic lights.",   1)

    results = store.search(SESS, "sticky note")
    assert len(results) == 1, f"Expected 1 result for 'sticky note', got {len(results)}"
    assert results[0]["term"] == "cache"
    assert results[0]["match_in"] == "analogy"
    print("[OK] test_search_matches_analogy_body")


def test_search_returns_empty_for_no_match():
    """search() returns [] when no stored entry matches the query."""
    store = make_store()
    store.save(SESS, "api",     "An API lets apps communicate.", "", 0)
    store.save(SESS, "latency", "The delay before data arrives.", "", 0)

    results = store.search(SESS, "blockchain")
    assert results == [], f"Expected empty list, got {results}"
    print("[OK] test_search_returns_empty_for_no_match")


def test_search_ranking_term_before_body():
    """search() ranks term-name matches higher than definition/analogy matches."""
    store = make_store()
    # 'cache' matches by term name; 'latency' matches because 'cache' is mentioned in its definition
    store.save(SESS, "cache",   "Fast temporary storage layer.",                  "", 0)
    store.save(SESS, "latency", "Delay caused by slow cache retrieval overhead.",  "", 1)

    results = store.search(SESS, "cache")
    assert len(results) == 2, f"Expected 2 results, got {len(results)}"
    assert results[0]["term"] == "cache",   "Term-name match should be ranked first"
    assert results[0]["match_in"] == "term"
    assert results[1]["term"] == "latency"
    assert results[1]["match_in"] == "definition"
    print("[OK] test_search_ranking_term_before_body")


def test_search_case_insensitive():
    """search() is case-insensitive — 'API', 'api', 'Api' all return the same results."""
    store = make_store()
    store.save(SESS, "api", "An API lets apps communicate.", "", 0)

    for variant in ("API", "Api", "api", "aPi"):
        results = store.search(SESS, variant)
        assert len(results) == 1, f"Expected 1 result for query '{variant}', got {len(results)}"
    print("[OK] test_search_case_insensitive")


def test_search_empty_query_returns_empty():
    """search() with an empty/whitespace query returns [] without error."""
    store = make_store()
    store.save(SESS, "api", "An API lets apps communicate.", "", 0)

    assert store.search(SESS, "")   == []
    assert store.search(SESS, "  ") == []
    print("[OK] test_search_empty_query_returns_empty")


# ---------------------------------------------------------------------------
# Runner (standalone — no pytest required)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        # WRITE
        test_save_inserts_new_row,
        test_save_with_analogy,
        test_save_replace_no_duplicate,
        test_save_multiple_terms,
        # READ (exact recall)
        test_recall_returns_none_for_missing_term,
        test_recall_is_case_insensitive,
        test_recall_all_returns_empty_dict_for_unknown_session,
        test_recall_all_returns_all_terms,
        test_recall_all_ordered_by_iteration,
        test_recall_isolated_between_sessions,
        # SEARCH (recall by query)
        test_search_matches_term_name,
        test_search_matches_definition_body,
        test_search_matches_analogy_body,
        test_search_returns_empty_for_no_match,
        test_search_ranking_term_before_body,
        test_search_case_insensitive,
        test_search_empty_query_returns_empty,
        # CLEAR
        test_clear_removes_only_target_session,
        # FACTORY
        test_get_memory_store_returns_same_instance,
        # INTEGRATION
        test_perceive_reads_memory_context,
    ]

    print("=" * 60)
    print(" Memory Store — Save / Search / Recall / Clear Test Suite")
    print("=" * 60)
    print()

    passed = 0
    failed = 0
    for test_fn in tests:
        try:
            test_fn()
            passed += 1
        except Exception as e:
            print(f"[FAIL] {test_fn.__name__}: {e}")
            failed += 1

    print()
    print("=" * 60)
    print(f" Results: {passed} passed, {failed} failed out of {len(tests)} tests")
    print("=" * 60)
    if failed == 0:
        print(" All tests passed. Save + Search + Recall + Clear are working correctly.")
    else:
        print(" Some tests FAILED. Check output above.")

