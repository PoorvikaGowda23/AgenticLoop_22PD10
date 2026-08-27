"""Tests for Milestone 3 — Harness Engineering (Retry, Fallbacks, Guardrails, Config)."""

import pytest
from config.harness_config import load_config, HarnessConfig, RetryConfig, GuardrailConfig
from harness.retry import compute_backoff_delay, retry_with_backoff
from harness.fallbacks import (
    fallback_unparseable_llm,
    fallback_tool_failure,
    fallback_iteration_cap,
    fallback_memory_failure,
)
from harness.guardrails import GuardrailsEngine, TokenBudgetExceededError, StuckLoopError
from agent.state import LoopState


# ---------------------------------------------------------------------------
# 1. Config Loader Tests
# ---------------------------------------------------------------------------

def test_config_loader_default():
    cfg = load_config()
    assert isinstance(cfg, HarnessConfig)
    assert cfg.model.name == "llama-3.3-70b-versatile"
    assert cfg.retry.max_retries == 4
    assert cfg.guardrails.max_token_budget == 15000


# ---------------------------------------------------------------------------
# 2. Retry Logic & Backoff Calculation Tests
# ---------------------------------------------------------------------------

def test_compute_backoff_delay_bounds():
    # Attempt 0: initial_delay 1.0 ± 25% jitter -> between 0.75 and 1.25
    delay0 = compute_backoff_delay(attempt=0, initial_delay=1.0, jitter_pct=0.25)
    assert 0.5 <= delay0 <= 1.5

    # Attempt 3: initial_delay 1.0 * (2^3) = 8.0 ± 25% -> between 6.0 and 10.0
    delay3 = compute_backoff_delay(attempt=3, initial_delay=1.0, backoff_factor=2.0, jitter_pct=0.25)
    assert 5.0 <= delay3 <= 11.0

    # Max delay cap
    delay_capped = compute_backoff_delay(attempt=10, initial_delay=1.0, max_delay=16.0, jitter_pct=0.0)
    assert delay_capped == 16.0


def test_retry_decorator_succeeds_on_retry():
    attempts = 0

    @retry_with_backoff(config=RetryConfig(max_retries=3, initial_delay_sec=0.01))
    def flaky_fn():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ValueError("Intermittent failure")
        return "success"

    result = flaky_fn()
    assert result == "success"
    assert attempts == 3


def test_retry_decorator_raises_after_max_retries():
    attempts = 0

    @retry_with_backoff(config=RetryConfig(max_retries=2, initial_delay_sec=0.01))
    def failing_fn():
        nonlocal attempts
        attempts += 1
        raise RuntimeError("Persistent failure")

    with pytest.raises(RuntimeError):
        failing_fn()
    assert attempts == 3  # 1 initial call + 2 retries


# ---------------------------------------------------------------------------
# 3. Fallback Strategies Tests
# ---------------------------------------------------------------------------

def test_fallback_unparseable_llm_with_remaining_terms():
    state = LoopState(task="The API has high latency.")
    state.remaining_terms = ["api", "latency"]
    fb = fallback_unparseable_llm(state, Exception("Bad JSON"))
    assert fb["action"] == "jargon_lookup"
    assert fb["action_input"]["terms"] == ["api", "latency"]


def test_fallback_unparseable_llm_without_remaining_terms():
    state = LoopState(task="Clean text.")
    state.remaining_terms = []
    fb = fallback_unparseable_llm(state, Exception("Bad JSON"))
    assert fb["action"] == "readability_score"


def test_fallback_tool_failure():
    fb = fallback_tool_failure("jargon_lookup", {"terms": ["api"]}, Exception("Timeout"))
    assert fb["fallback_applied"] is True
    assert "failed" in fb["error"]
    assert fb["output"] is None


def test_fallback_iteration_cap():
    state = LoopState(task="Complex passage.")
    updated = fallback_iteration_cap(state, max_iterations=5)
    assert updated.done is True
    assert "[FALLBACK: Iteration cap of 5 reached]" in updated.final_answer


def test_fallback_memory_failure():
    fb = fallback_memory_failure("sess123", Exception("DB Locked"))
    assert "_memory_error" in fb
    assert fb["_known_terms"] == []


# ---------------------------------------------------------------------------
# 4. Guardrails Tests
# ---------------------------------------------------------------------------

def test_guardrails_token_budget_exceeded():
    engine = GuardrailsEngine(config=GuardrailConfig(max_token_budget=100))
    # 500 chars -> ~125 tokens > 100 limit
    with pytest.raises(TokenBudgetExceededError):
        engine.track_tokens("a" * 300, "b" * 200)


def test_guardrails_stuck_loop_detection():
    engine = GuardrailsEngine(config=GuardrailConfig(max_repeated_actions=3))
    # Execute same action 2 times -> OK
    engine.check_stuck_loop("jargon_lookup", {"terms": ["api"]})
    engine.check_stuck_loop("jargon_lookup", {"terms": ["api"]})

    # 3rd time -> raises StuckLoopError
    with pytest.raises(StuckLoopError):
        engine.check_stuck_loop("jargon_lookup", {"terms": ["api"]})
