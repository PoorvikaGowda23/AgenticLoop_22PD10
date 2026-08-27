"""Step 4: Reflect — Evaluates act results, updates state, and performs completion check."""

import re
from agent.state import LoopState


def reflect(result: dict, state: LoopState) -> LoopState:
    """Evaluates the result of the last action, updates state, and performs completion check.

    Args:
        result: Execution result dictionary produced by act().
        state: The current LoopState object.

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

    # 2. Process tool output on success (error is None)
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


    elif tool_name == "readability_score" and tool_error is None:
        raw_score = result.get("output")
        tool_input = result.get("input") or {}
        evaluated_text = tool_input.get("text", "").strip()
        if evaluated_text:
            state.current_draft = evaluated_text
        if raw_score is not None:
            state.current_readability = float(raw_score)


    # 3. Completion check
    # State is done if readability is achieved (<= target), OR if remaining_terms is empty and score is set.
    is_readability_ok = (
        state.current_readability is not None
        and state.current_readability <= state.target_readability
    )
    is_terms_empty = len(state.remaining_terms) == 0

    if is_readability_ok or (is_terms_empty and state.current_readability is not None):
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
        "reflection_summary": state.reflection_summary
    })

    return state
