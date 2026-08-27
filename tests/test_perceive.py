"""Unit tests for Step 1: Perceive."""

from agent.state import LoopState
from agent.perceive import perceive


def test_perceive_iteration_zero_extracts_seed_and_phrase_terms():
    passage = "The API has high latency because synchronous calls block the event loop, reducing throughput. This can cause request coalescing issues under load."
    state = LoopState(task=passage)

    updated = perceive(state)
    assert updated.current_draft == passage
    assert "api" in updated.remaining_terms or "API" in [t.upper() for t in updated.remaining_terms]
    assert "latency" in updated.remaining_terms
    assert "request coalescing" in [t.lower() for t in updated.remaining_terms]


def test_perceive_later_iterations_retains_remaining_terms():
    state = LoopState(task="Original passage", iteration=1, remaining_terms=["request coalescing"])
    updated = perceive(state)
    assert updated.remaining_terms == ["request coalescing"]
