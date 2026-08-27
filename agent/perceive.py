"""Step 1: Perceive — Structures input task and identifies jargon terms."""

import re
from agent.state import LoopState
from tools.handlers import SEED_JARGON_DICT
from memory.memory_store import get_memory_store


def perceive(state: LoopState, session_id: str = "") -> LoopState:
    """Perceives the current draft, identifies technical jargon terms, and updates state.

    Scans `state.current_draft` on EVERY iteration (not only iteration 0) so that
    new complex terms introduced inside definitions are also caught and queued.

    Memory Integration (Milestone 2):
      - Calls memory.recall_all(session_id) at the start of every iteration.
      - Stores the full recalled glossary in state.memory_context so reason() can
        reference already-known definitions without making redundant LLM calls.
      - Terms found in memory are still added to remaining_terms (reflect() needs
        them to inline definitions into the draft) but are flagged in
        state.memory_context["_known_terms"] so reason() knows a stored answer exists.

    On iteration 0:
      - Sets state.current_draft = state.task before scanning.

    On later iterations:
      - Re-scans the already-updated draft for any new terms introduced by prior definitions.
      - Skips terms that are already annotated as "term (...)" in the draft.
      - Merges newly found terms into remaining_terms without duplicating already-queued ones.

    Args:
        state: The current LoopState object.
        session_id: Logical session identifier used to recall the persistent glossary
                    from SQLite memory. If empty, memory recall is skipped.

    Returns:
        Updated LoopState object.
    """
    # ── Milestone 2: Recall full session glossary from SQLite ──────────────
    if session_id:
        memory = get_memory_store()
        recalled = memory.recall_all(session_id)  # {term: {definition, analogy, iteration_first_seen}}
        # Merge glossary into memory_context, preserving any private "_" keys already set
        private_keys = {k: v for k, v in state.memory_context.items() if k.startswith("_")}
        state.memory_context = {**recalled, **private_keys}
        # "_known_terms" is the flag list read by reason() to skip redundant LLM lookups
        state.memory_context["_known_terms"] = list(recalled.keys())
    else:
        if not state.memory_context:
            state.memory_context = {}
        state.memory_context.setdefault("_known_terms", [])

    if state.iteration == 0:
        state.current_draft = state.task

    draft_text = state.current_draft

    # Build set of terms already queued to avoid duplicates
    already_queued = {t.lower() for t in state.remaining_terms}

    new_terms: list[str] = []

    # 1. Match against SEED_JARGON_DICT keys (case-insensitive)
    for seed_term in SEED_JARGON_DICT.keys():
        pattern = rf'\b{re.escape(seed_term)}\b'
        # Check if term exists in text AND is not already followed by parenthetical annotation "term ("
        if re.search(pattern, draft_text, re.IGNORECASE):
            annotated_pattern = rf'\b{re.escape(seed_term)}\b\s*\('
            is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
            key = seed_term.lower()
            if not is_annotated and key not in already_queued:
                new_terms.append(seed_term)

    # 2. Heuristic for technical phrases not in seed dict (e.g., 'request coalescing')
    tech_phrase_matches = re.findall(
        r'\b(?:request|event|data|cache|network|service|thread|memory)\s+'
        r'(?:coalescing|clustering|invalidation|contention|starvation|thrashing|pooling)\b',
        draft_text,
        re.IGNORECASE
    )
    for phrase in tech_phrase_matches:
        phrase_clean = phrase.strip().lower()
        annotated_pattern = rf'\b{re.escape(phrase_clean)}\b\s*\('
        is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
        if not is_annotated and phrase_clean not in already_queued:
            new_terms.append(phrase_clean)

    # Merge newly discovered terms into remaining_terms
    if new_terms:
        state.remaining_terms = state.remaining_terms + new_terms

    # Classify remaining_terms into memory-known vs. fresh for the perceive log
    known_terms = set(state.memory_context.get("_known_terms", []))
    memory_hits = [t for t in state.remaining_terms if t.lower() in known_terms]
    fresh_terms  = [t for t in state.remaining_terms if t.lower() not in known_terms]

    state.log_step("perceive", {
        "iteration": state.iteration,
        "new_terms_found": new_terms,
        "remaining_terms": state.remaining_terms,
        "memory_hits": memory_hits,    # terms with stored definitions — reason() can use these directly
        "fresh_terms": fresh_terms,    # terms needing a new LLM lookup
        "current_draft": state.current_draft
    })

    return state
