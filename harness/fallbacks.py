"""Fallback strategies for handling explicit failure modes in the agent loop."""

from typing import Dict, Any, List, Optional
from agent.state import LoopState


def fallback_unparseable_llm(state: LoopState, error: Exception) -> Dict[str, Any]:
    """Fallback 1: Handle unparseable or schema-invalid LLM response.

    If LLM output cannot be parsed after retries:
      - If fresh remaining terms exist, select up to 5 and generate a fallback
        jargon_lookup decision.
      - If no remaining terms, generate a readability_score or final_answer decision.

    Args:
        state: Current LoopState object.
        error: The parsing/validation exception encountered.

    Returns:
        Fallback decision dictionary.
    """
    remaining = state.remaining_terms
    if remaining:
        batch = remaining[:5]
        return {
            "thought": (
                f"[FALLBACK: LLM Parsing Failed: {str(error)[:100]}] "
                f"Defaulting to jargon_lookup for remaining terms: {batch}"
            ),
            "action": "jargon_lookup",
            "action_input": {"terms": batch},
            "final_answer": None,
        }
    else:
        return {
            "thought": f"[FALLBACK: LLM Parsing Failed: {str(error)[:100]}] All terms cleared; checking readability.",
            "action": "readability_score",
            "action_input": {"text": state.current_draft},
            "final_answer": None,
        }


def fallback_tool_failure(tool_name: str, tool_input: Dict[str, Any], error: Exception) -> Dict[str, Any]:
    """Fallback 2: Handle failed tool call execution without crashing the loop.

    Args:
        tool_name: Name of tool that failed.
        tool_input: Input dictionary passed to tool.
        error: Exception encountered during tool execution.

    Returns:
        Structured observation dictionary marked with error status.
    """
    return {
        "tool": tool_name,
        "input": tool_input,
        "output": None,
        "error": f"Tool '{tool_name}' failed: {str(error)}",
        "fallback_applied": True,
    }


def fallback_iteration_cap(state: LoopState, max_iterations: int) -> LoopState:
    """Fallback 3: Handle reaching maximum iteration cap safely.

    Instead of leaving state unhandled, mark state.done=True and attach
    the best intermediate draft achieved so far as final_answer.

    Args:
        state: Current LoopState object.
        max_iterations: Configured maximum iterations limit.

    Returns:
        Updated LoopState object.
    """
    state.done = True
    best_draft = state.current_draft if state.current_draft else state.task
    state.final_answer = f"[FALLBACK: Iteration cap of {max_iterations} reached] {best_draft}"
    state.log_step("reflect", {
        "done": True,
        "reason": "iteration_cap_fallback",
        "max_iterations": max_iterations,
        "final_answer": state.final_answer,
    })
    return state


def fallback_memory_failure(session_id: str, error: Exception) -> Dict[str, Dict[str, Any]]:
    """Fallback 4: Handle SQLite memory backend failure.

    Returns an empty memory dict to allow the perceive/reflect pipeline
    to proceed safely without persisting to SQLite.

    Args:
        session_id: Logical session identifier.
        error: Exception raised by SQLite backend.

    Returns:
        Empty memory dict fallback.
    """
    return {
        "_memory_error": {"error": f"Memory backend failed for session '{session_id}': {str(error)}"},
        "_known_terms": []
    }
