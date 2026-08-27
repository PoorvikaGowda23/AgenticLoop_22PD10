"""Step 4: Reflect — Evaluates act results, updates state, and performs completion check."""

import re
from agent.state import LoopState
from memory.memory_store import get_memory_store


def reflect(result: dict, state: LoopState, session_id: str = "") -> LoopState:
    """Evaluates the result of the last action, updates state, and performs completion check.

    After a term is successfully simplified via jargon_lookup or generate_analogy,
    the resolved definition/analogy is persisted to the SQLite MemoryStore so that
    future sessions can skip redundant LLM calls for already-known terms.

    Args:
        result: Execution result dictionary produced by act().
        state: The current LoopState object.
        session_id: Logical session identifier used as the MemoryStore key.
                    If empty, memory persistence is skipped (backward-compatible).

    Returns:
        Updated LoopState object.
    """
    # 1. If reason() produced a final_answer, mark state as done and return immediately
    if state.last_action and state.last_action.get("final_answer"):
        final_text = state.last_action["final_answer"]
        state.done = True
        state.final_answer = final_text
        state.current_draft = final_text
        state.log_step("reflect", {
            "done": True,
            "reason": "final_answer_produced",
            "final_answer": final_text
        })
        return state

    # 2a. MEMORY REUSE — action=null and memory terms still pending
    # When reason() follows RULE 1 (memory-first) it sets action=null and skips
    # tool calls for known terms. Reflect handles this by pulling definitions
    # straight from state.memory_context and inlining them into the draft.
    skipped = result.get("skipped", False)
    action_was_null = (not result.get("tool")) and (not result.get("error"))
    known_terms_set = set(state.memory_context.get("_known_terms", []))
    memory_pending  = [t for t in state.remaining_terms if t.lower() in known_terms_set]

    if (skipped or action_was_null) and memory_pending:
        inlined_from_memory: list[str] = []
        for term in memory_pending:
            entry = state.memory_context.get(term.lower())
            if not isinstance(entry, dict):
                continue
            definition = entry.get("definition", "").strip()
            if not definition:
                continue

            # Inline into draft exactly like a tool result would
            pattern = re.compile(rf'\b{re.escape(term)}\b', re.IGNORECASE)
            if pattern.search(state.current_draft) and definition.lower() not in state.current_draft.lower():
                state.current_draft = pattern.sub(f"{term} ({definition})", state.current_draft, count=1)
            elif definition.lower() not in state.current_draft.lower():
                state.current_draft = f"{state.current_draft}\n\nNote on {term}: {definition}"

            # Remove from remaining_terms
            state.remaining_terms = [
                t for t in state.remaining_terms if t.lower() != term.lower()
            ]
            inlined_from_memory.append(term)

        if inlined_from_memory:
            state.log_step("reflect", {
                "memory_reuse": True,
                "inlined_from_memory": inlined_from_memory,
                "remaining_terms": state.remaining_terms,
                "current_draft": state.current_draft[:200],
            })

    # 2b. Process live tool output on success (error is None)
    tool_name = result.get("tool")
    tool_error = result.get("error")

    if tool_name in ("jargon_lookup", "generate_analogy") and tool_error is None:
        output = result.get("output")
        tool_input = result.get("input") or {}

        # Build dictionary of {term: explanation} (supports batch dict or single string)
        definitions: dict[str, str] = {}
        if isinstance(output, dict):
            definitions = {k.strip(): str(v).strip() for k, v in output.items() if str(v).strip()}
        elif isinstance(output, str) and output.strip():
            single_term = (tool_input.get("term") or "").strip()
            if not single_term and tool_input.get("terms"):
                single_term = tool_input["terms"][0]
            if single_term:
                definitions[single_term] = output.strip()

        for term, explanation in definitions.items():
            if term and explanation:
                # Guard: if term already has a parenthetical explanation in the draft, skip inline.
                # This prevents double-brackets like: term (definition) (analogy)
                already_inlined = bool(re.search(
                    rf'\b{re.escape(term)}\b\s*\(', state.current_draft, re.IGNORECASE
                ))

                if not already_inlined:
                    # Inline explanation into current draft next to the term if present
                    pattern = re.compile(rf'\b{re.escape(term)}\b', re.IGNORECASE)
                    if pattern.search(state.current_draft) and explanation.lower() not in state.current_draft.lower():
                        state.current_draft = pattern.sub(f"{term} ({explanation})", state.current_draft, count=1)
                    elif explanation.lower() not in state.current_draft.lower():
                        state.current_draft = f"{state.current_draft}\n\nNote on {term}: {explanation}"

                # Remove term from remaining_terms (case-insensitive)
                state.remaining_terms = [
                    t for t in state.remaining_terms if t.lower() != term.lower()
                ]

                # Persist to SQLite memory if session_id is provided.
                # jargon_lookup provides a definition; generate_analogy provides an analogy.
                # Save whichever is available — don't block on having both.
                if session_id:
                    memory = get_memory_store()
                    is_analogy_tool = (tool_name == "generate_analogy")
                    definition_to_save = "" if is_analogy_tool else explanation
                    analogy_to_save   = explanation if is_analogy_tool else ""

                    # If a prior entry exists, merge rather than overwrite the other field
                    existing = memory.recall(session_id, term)
                    if existing:
                        if not definition_to_save:
                            definition_to_save = existing.get("definition", "")
                        if not analogy_to_save:
                            analogy_to_save = existing.get("analogy", "")

                    memory.save(
                        session_id=session_id,
                        term=term,
                        definition=definition_to_save,
                        analogy=analogy_to_save,
                        iteration=state.iteration,
                    )


    elif tool_name == "readability_score" and tool_error is None:
        raw_score = result.get("output")
        tool_input = result.get("input") or {}
        evaluated_text = tool_input.get("text", "").strip()
        if evaluated_text:
            state.current_draft = evaluated_text
        if raw_score is not None:
            state.current_readability = float(raw_score)


    # 3. Completion check
    # State is done if:
    #   (a) readability score achieved (<= target), OR
    #   (b) remaining_terms is empty — all jargon has been simplified (regardless of readability score)
    is_readability_ok = (
        state.current_readability is not None
        and state.current_readability <= state.target_readability
    )
    is_terms_empty = len(state.remaining_terms) == 0

    if is_readability_ok or is_terms_empty:
        state.done = True
        state.final_answer = state.current_draft
    else:
        # Build reflection_summary for subsequent iterations
        readability_str = f"{state.current_readability:.2f}" if state.current_readability is not None else "unassessed"
        state.reflection_summary = (
            f"Remaining terms to simplify: {state.remaining_terms}. "
            f"Current readability score: {readability_str} (Target <= {state.target_readability:.1f})."
        )


    state.log_step("reflect", {
        "done": state.done,
        "remaining_terms": state.remaining_terms,
        "current_readability": state.current_readability,
        "reflection_summary": state.reflection_summary,
        "memory_session_id": session_id or "(not persisted)"
    })

    return state
