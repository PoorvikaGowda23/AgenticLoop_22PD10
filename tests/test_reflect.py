"""Unit tests for Step 4: Reflect."""

from agent.state import LoopState
from agent.reflect import reflect


def test_reflect_final_answer_exit():
    state = LoopState(task="test", last_action={"final_answer": "Final plain text."})
    updated = reflect({"skipped": True}, state)

    assert updated.done is True
    assert updated.final_answer == "Final plain text."


def test_reflect_tool_result_updates_draft_and_remaining_terms():
    state = LoopState(task="The API is fast", current_draft="The API is fast", remaining_terms=["API"])
    result = {"tool": "jargon_lookup", "input": {"term": "API"}, "output": "digital messenger", "error": None}

    updated = reflect(result, state)
    assert "digital messenger" in updated.current_draft
    assert "API" not in updated.remaining_terms


def test_reflect_completion_check():
    state = LoopState(
        task="Test passage",
        current_draft="Simple passage text.",
        remaining_terms=[],
        current_readability=5.0,
        target_readability=8.0
    )
    updated = reflect({"tool": "readability_score", "input": {"text": "Simple passage text."}, "output": 5.0, "error": None}, state)

    assert updated.done is True
    assert updated.final_answer == "Simple passage text."
