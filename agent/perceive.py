"""Step 1: Perceive — Structures input task and identifies jargon terms."""

import re
from agent.state import LoopState
from tools.handlers import SEED_JARGON_DICT


def perceive(state: LoopState) -> LoopState:
    """Perceives the current draft, identifies technical jargon terms, and updates state.

    Scans `state.current_draft` on EVERY iteration (not only iteration 0) so that
    new complex terms introduced inside definitions are also caught and queued.

    On iteration 0:
      - Sets state.current_draft = state.task before scanning.

    On later iterations:
      - Re-scans the already-updated draft for any new terms introduced by prior definitions.
      - Skips terms that are already annotated as "term (...)" in the draft.
      - Merges newly found terms into remaining_terms without duplicating already-queued ones.

    Args:
        state: The current LoopState object.

    Returns:
        Updated LoopState object.
    """
    # TODO: Milestone 2 - Wire in memory recall here (e.g., memory_store.recall(state.session_id))
    if not state.memory_context:
        state.memory_context = {}

    if state.iteration == 0:
        state.current_draft = state.task

    draft_text = state.current_draft

    # Build set of terms already annotated in the draft as "term (...)"
    already_annotated = set(
        m.lower() for m in re.findall(r'(\b[\w ]+\b)\s*\(', draft_text)
    )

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

    state.log_step("perceive", {
        "iteration": state.iteration,
        "new_terms_found": new_terms,
        "remaining_terms": state.remaining_terms,
        "current_draft": state.current_draft
    })

    return state
