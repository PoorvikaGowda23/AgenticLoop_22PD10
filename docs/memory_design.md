# Memory Design — Jargon Simplification Agent

## 1. Backend Choice: SQLite (Exact-Match Lookup)

### Why SQLite over a vector store

The agent's job is to produce **consistent, repeatable explanations** of specific
technical terms. For this use case, exact-match lookup is strictly better than
semantic/vector similarity:

| Concern | SQLite exact-match | Vector store |
|---|---|---|
| **Consistency** | Returns the *same* stored definition every time for `"latency"` | May return different neighbours depending on embedding drift |
| **Precision** | A query for `"api"` only returns the `"api"` row | May surface `"endpoint"` or `"http"` as similar — unwanted noise |
| **Correctness** | The agent chose and validated this definition previously; it should be reused verbatim | Approximate match may silently substitute a related but different definition |
| **Auditability** | Every stored row is a plain SQL record — trivially inspectable with any SQLite viewer | Embeddings are opaque floating-point vectors |
| **Dependencies** | `stdlib sqlite3` — zero extra packages | Requires `sentence-transformers`, a model download, and GPU/CPU inference |
| **Latency** | Sub-millisecond indexed lookup | Model inference adds 50–500 ms per query |

> **Design principle**: In jargon simplification, the *identity* of a term matters
> more than its *semantic neighbourhood*. `"latency"` and `"delay"` are related
> concepts, but if the agent already explained `"latency"`, it should retrieve that
> exact explanation — not a fuzzy approximation of what it knows about delays.

A `search(session_id, query)` method is also provided for **free-text keyword
lookup** (substring match across term + definition + analogy) — this satisfies
the "recall relevant context given a query" requirement without any vector
infrastructure, and its results are fully deterministic and auditable.

---

## 2. Table Schema

**File:** `memory/memory_store.py` → `MemoryStore.__init__()`

```sql
CREATE TABLE IF NOT EXISTS term_memory (
    session_id          TEXT    NOT NULL,
    term                TEXT    NOT NULL,
    definition          TEXT    NOT NULL DEFAULT '',
    analogy             TEXT    NOT NULL DEFAULT '',
    iteration_first_seen INTEGER NOT NULL DEFAULT 0,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id, term)
);
```

### Column explanations

| Column | Type | Purpose |
|---|---|---|
| `session_id` | `TEXT` | Logical key grouping runs that share memory (e.g. `"demo_session_1"`) |
| `term` | `TEXT` | The jargon term, stored lowercase-normalised |
| `definition` | `TEXT` | Plain-English definition produced by `jargon_lookup` |
| `analogy` | `TEXT` | Real-world analogy produced by `generate_analogy` (may be empty) |
| `iteration_first_seen` | `INTEGER` | Loop iteration index when this term was first resolved |
| `created_at` | `TIMESTAMP` | Wall-clock time of the insert (for debugging / audit) |

**Primary key** is `(session_id, term)` — enforces one row per term per session.
`INSERT OR REPLACE` is used by `save()` so calling it twice never creates a
duplicate; it merges the new values instead.

**Pragma:** `PRAGMA journal_mode=WAL` is set on connection open for safe
concurrent access (multiple agent steps may read simultaneously).

---

## 3. Where Memory is Read vs Written

```
Iteration N
──────────────────────────────────────────────────────────────────
  ┌─────────┐    READ     ┌────────┐    builds prompt   ┌────────┐
  │ perceive│ ──────────► │ reason │ ─────────────────► │  act   │
  │         │ recall_all  │        │  "Already known:"  │        │
  └─────────┘             └────────┘                    └────────┘
       │                                                     │
       │  sets state.memory_context                          │ tool result
       │  sets state.remaining_terms                         ▼
       │                                              ┌─────────┐
       │                                              │ reflect │
       │                                              │         │  WRITE
       └──────────────────────────────────────────────┤         │ ───────► SQLite
                                                      └─────────┘  save()
```

### READ — `agent/perceive.py`

Called **at the start of every iteration**, before any LLM call:

```python
# agent/perceive.py
memory = get_memory_store()
known  = memory.recall_all(session_id)          # SELECT * WHERE session_id = ?

state.memory_context = known                    # full {term: {definition, analogy, ...}}
state.memory_context["_known_terms"] = list(known.keys())

memory_hits  = [t for t in remaining if t in known]   # already stored
fresh_terms  = [t for t in remaining if t not in known]  # need LLM
```

`perceive()` logs `memory_hits` and `fresh_terms` into `state.history` so the
trace captures exactly which terms were recalled vs which needed an LLM call.

### WRITE — `agent/reflect.py`

Called **after every successful tool result**, only when `session_id` is set:

```python
# agent/reflect.py — after jargon_lookup or generate_analogy succeeds
memory = get_memory_store()
existing = memory.recall(session_id, term)       # check for prior partial entry

# Merge: don't overwrite the other field if it already has a value
definition_to_save = "" if is_analogy_tool else explanation
analogy_to_save    = explanation if is_analogy_tool else ""
if existing:
    if not definition_to_save: definition_to_save = existing["definition"]
    if not analogy_to_save:    analogy_to_save    = existing["analogy"]

memory.save(session_id, term, definition_to_save, analogy_to_save, state.iteration)
```

Terms that are reused from memory (`memory_reuse=True` in `reflect`) are **not**
re-written — the existing SQLite row is preserved as-is.

---

## 4. Memory Operations API

```python
from memory.memory_store import get_memory_store

store = get_memory_store()            # shared singleton (memory.db)

# SAVE — insert or replace
store.save(session_id, term, definition, analogy, iteration)

# RECALL — exact term lookup
entry = store.recall(session_id, "latency")
# → {"definition": "...", "analogy": "...", "iteration_first_seen": 0} | None

# RECALL ALL — full session glossary
glossary = store.recall_all(session_id)
# → {"api": {...}, "latency": {...}, ...}

# SEARCH — recall relevant context given a free-text query
results = store.search(session_id, "delay")
# → [{"term": "latency", "definition": "...", "match_in": "definition", ...}]

# CLEAR — wipe a session
store.clear(session_id)
```

---

## 5. Worked Example: Cross-Session Memory Recall

This section uses **real values** from the two-run demo
(`session_id = "demo_session_1"`).

### Passages used

| Run | Passage |
|---|---|
| **Run 1** | `"The microservices architecture suffers from severe memory contention and thread starvation because synchronous database calls bypass the distributed cache. This reduces overall throughput and increases endpoint latency across the API, causing network invalidation under heavy load."` |
| **Run 2** | `"High API latency is often caused by cache misses, where the system must fetch data from slower storage instead of the fast cache layer, increasing endpoint response times and reducing overall throughput."` |

Terms in common: **`api`, `latency`, `cache`, `throughput`, `endpoint`**

---

### Run 1 — Iteration 0 (fresh lookup, nothing in memory)

**`perceive` log:**
```
memory_hits : []
fresh_terms : ['api', 'latency', 'synchronous', 'throughput', 'cache',
               'endpoint', 'memory contention', 'network invalidation']
remaining   : (all 8 terms)
```

**`reason` decision:**
```json
{
  "thought": "There are 8 fresh jargon terms to simplify. Following the
              chunked batching rule, I will look up the first 5 terms in a
              single batch: 'api', 'latency', 'synchronous', 'throughput',
              and 'cache'.",
  "action": "jargon_lookup",
  "action_input": {"terms": ["api", "latency", "synchronous", "throughput", "cache"]}
}
```

**`reflect` result:**
```
inlined_from_memory : []          ← tool call, not memory reuse
remaining_terms     : ['endpoint', 'memory contention', 'network invalidation']
reflection_summary  : "Remaining terms to simplify: ['endpoint',
                       'memory contention', 'network invalidation'].
                       Current readability score: unassessed (Target <= 8.0)."
```

**→ `reflect()` calls `memory.save()` for each of the 5 resolved terms.**

---

### Run 1 — Iteration 1 (second batch lookup)

**`reason` decision:**
```json
{
  "thought": "There are three fresh terms remaining: 'endpoint', 'memory
              contention', and 'network invalidation'. Following Rule 2, I
              will batch them into a single jargon_lookup call.",
  "action": "jargon_lookup",
  "action_input": {"terms": ["endpoint", "memory contention", "network invalidation"]}
}
```

**`reflect` result:**
```
remaining_terms : []
```

**→ `memory.save()` called for the remaining 3 terms. SQLite now has 8 rows.**

```
[memory] 8 term(s) now stored under session 'demo_session_1':
  iter=0  api                : An API (Application Programming Interface) is a digital...
  iter=0  cache              : A cache is a high-speed temporary storage layer...
  iter=0  latency            : Latency is the delay or waiting time between sending...
  iter=0  synchronous        : Synchronous operations execute one after another in order...
  iter=0  throughput         : Throughput is the total amount of work or data processed...
  iter=1  endpoint           : An endpoint is a specific web address or URL where an API...
  iter=1  memory contention  : When several programs or parts of a program try to use...
  iter=1  network invalidation: When information stored locally is no longer correct...
```

---

### Run 2 — Iteration 0 (5 memory hits, 0 fresh terms, 0 LLM lookups)

**`perceive` log** (printed before any LLM call):
```
_known_terms  : ['api', 'cache', 'latency', 'synchronous', 'throughput',
                 'endpoint', 'memory contention', 'network invalidation']
memory_hits   : ['api', 'latency', 'throughput', 'cache', 'endpoint']
fresh_terms   : []
```

**state.memory_context snapshot** (passed to `reason()`):
```
--- ALREADY KNOWN (from memory — do NOT call jargon_lookup) ---
  Already known: api: An API (Application Programming Interface) is a digital
                     messenger that allows different software applications to
                     communicate and share data with each other.
  Already known: latency: Latency is the delay or waiting time between sending
                          a request and receiving a response over a network.
  Already known: throughput: Throughput is the total amount of work or data
                             processed by a system within a given timeframe.
  Already known: cache: A cache is a high-speed temporary storage layer that
                        keeps frequently used data easily accessible to speed
                        up future requests.
  Already known: endpoint: An endpoint is a specific web address or URL where
                           an API receives requests and returns resources.
```

**`reason` decision — redundant tool call skipped:**
```json
{
  "thought": "Terms 'api', 'latency', 'throughput', 'cache', and 'endpoint'
              were already simplified in a prior session. Reusing stored
              definitions for all of them. No tool call needed.",
  "action": null,
  "action_input": null
}
```

**`reflect` result:**
```
memory_reuse        : True
inlined_from_memory : ['api', 'latency', 'throughput', 'cache', 'endpoint']
remaining_terms     : []    ← all 5 terms resolved without any LLM call
```

---

### Impact: Iteration count and LLM calls

| Metric | Run 1 | Run 2 |
|---|---|---|
| Total iterations | 3 | **2** |
| `jargon_lookup` calls | 2 | **0** |
| `fresh_terms` at iteration 0 | 8 | **0** |
| `memory_hits` at iteration 0 | 0 | **5** |
| Final readability | 12.98 | 12.92 |

> Run 2 completed in **2 iterations** (one memory-reuse pass + one
> readability check) vs **3 iterations** for Run 1 (two LLM batch lookups +
> one readability check). Every stored definition was reused **verbatim**,
> ensuring the explanation of `"latency"` in passage 2 is identical to the
> explanation the agent produced in passage 1 — no hallucination risk on
> repeated terms.
