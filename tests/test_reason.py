"""Unit tests for Step 2: Reason decision schema and error validation."""

import pytest
from agent.reason import AgentDecision, MalformedResponseError


def test_agent_decision_validation():
    valid = AgentDecision(thought="Reasoning trace", action="jargon_lookup", action_input={"term": "API"})
    assert valid.action == "jargon_lookup"
    assert valid.action_input == {"term": "API"}

    final_valid = AgentDecision(thought="Finished", action=None, action_input=None, final_answer="Done text")
    assert final_valid.final_answer == "Done text"


def test_agent_decision_invalid_action():
    with pytest.raises(Exception):
        AgentDecision(thought="Reasoning trace", action="invalid_tool_action")
