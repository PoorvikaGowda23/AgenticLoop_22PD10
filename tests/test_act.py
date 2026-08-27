"""Unit tests for Step 3: Act."""

from agent.state import LoopState
from agent.act import act


def test_act_skipped_when_action_is_none():
    state = LoopState(task="test")
    decision = {"thought": "Done", "action": None, "action_input": None, "final_answer": "Final text"}

    result = act(decision, state)
    assert result == {"skipped": True}
    assert state.last_result == {"skipped": True}


def test_act_executes_valid_tool():
    state = LoopState(task="test")
    decision = {"thought": "Score draft", "action": "readability_score", "action_input": {"text": "Simple test passage."}}

    result = act(decision, state)
    assert result["tool"] == "readability_score"
    assert result["error"] is None
    assert isinstance(result["output"], float)


def test_act_handles_pydantic_validation_error():
    state = LoopState(task="test")
    # Missing required 'text' parameter for readability_score
    decision = {"thought": "Score draft", "action": "readability_score", "action_input": {}}

    result = act(decision, state)
    assert result["tool"] == "readability_score"
    assert result["output"] is None
    assert result["error"] is not None
