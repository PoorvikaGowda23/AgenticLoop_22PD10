"""Unit tests for agent.state.LoopState."""

import pytest
from pydantic import ValidationError
from agent.state import LoopState


def test_loop_state_defaults_and_validation():
    state = LoopState(task="Sample task")
    assert state.task == "Sample task"
    assert state.iteration == 0
    assert state.max_iterations == 8
    assert state.target_readability == 8.0
    assert state.done is False
    assert state.remaining_terms == []
    assert state.history == []


def test_loop_state_target_readability_validator():
    with pytest.raises(ValidationError):
        LoopState(task="Sample task", target_readability=0.0)

    with pytest.raises(ValidationError):
        LoopState(task="Sample task", target_readability=-5.0)


def test_loop_state_log_step():
    state = LoopState(task="Sample task")
    state.log_step("TEST_STEP", {"key": "value"})

    assert len(state.history) == 1
    assert state.history[0]["step"] == "TEST_STEP"
    assert state.history[0]["key"] == "value"
    assert "timestamp" in state.history[0]
