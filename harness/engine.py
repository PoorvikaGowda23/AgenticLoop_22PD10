"""Production Harness Engine orchestrating Retries, Guardrails, Fallbacks, and Logging."""

import time
from typing import Dict, Any, Optional

from config.harness_config import HarnessConfig, load_config
from harness.retry import retry_with_backoff
from harness.logger import StructuredLogger
from harness.guardrails import GuardrailsEngine, TokenBudgetExceededError, StuckLoopError
from harness.fallbacks import (
    fallback_unparseable_llm,
    fallback_tool_failure,
    fallback_iteration_cap,
    fallback_memory_failure,
)
from agent.state import LoopState
from agent.perceive import perceive
from agent.reason import reason, MalformedResponseError
from agent.act import act
from agent.reflect import reflect


class HarnessEngine:
    """Production harness wrapping the core agent loop with safety scaffolding."""

    def __init__(self, config: Optional[HarnessConfig] = None, session_id: str = "harness_session"):
        self.config = config or load_config()
        self.session_id = session_id
        self.logger = StructuredLogger(config=self.config.logging, session_id=session_id)
        self.guardrails = GuardrailsEngine(config=self.config.guardrails)

    def run(
        self,
        task: str,
        target_readability: float = 8.0,
        max_iterations: Optional[int] = None,
    ) -> LoopState:
        """Execute the agentic loop wrapped in harness scaffolding.

        Args:
            task: Raw technical passage to simplify.
            target_readability: Maximum target Flesch-Kincaid grade level.
            max_iterations: Optional max iterations override (defaults to config).

        Returns:
            Final updated LoopState object.
        """
        hard_cap = max_iterations or self.config.guardrails.max_iterations

        state = LoopState(
            task=task,
            target_readability=target_readability,
            max_iterations=hard_cap,
        )

        self.logger.log_event("START", "init", 0, {"task": task, "max_iterations": hard_cap})

        while not state.done:
            # ── 1. Guardrail Check: Iteration Cap ──────────────────────────
            if self.guardrails.check_iteration_cap(state.iteration):
                self.logger.log_event(
                    "GUARDRAIL", "loop", state.iteration,
                    {"reason": "max_iterations_reached", "cap": hard_cap},
                    level="WARNING"
                )
                state = fallback_iteration_cap(state, hard_cap)
                break

            iter_start = time.time()

            # ── Step 1: PERCEIVE (with memory failure fallback) ────────────
            t0 = time.time()
            try:
                state = perceive(state, session_id=self.session_id)
                dur_p = (time.time() - t0) * 1000
                self.logger.log_event(
                    "STEP", "perceive", state.iteration,
                    {
                        "remaining_terms": state.remaining_terms,
                        "memory_hits": state.history[-1].get("memory_hits", []),
                        "fresh_terms": state.history[-1].get("fresh_terms", []),
                    },
                    duration_ms=dur_p
                )
            except Exception as mem_err:
                dur_p = (time.time() - t0) * 1000
                self.logger.log_event(
                    "FALLBACK", "perceive", state.iteration,
                    {"error": str(mem_err)},
                    duration_ms=dur_p,
                    level="WARNING"
                )
                state.memory_context = fallback_memory_failure(self.session_id, mem_err)

            if state.done:
                break

            # ── Step 2: REASON (with retry & unparseable fallback) ─────────
            t0 = time.time()
            decision: Dict[str, Any] = {}

            def _on_retry(attempt: int, err: BaseException, delay: float) -> None:
                self.logger.log_event(
                    "RETRY", "reason", state.iteration,
                    {"attempt": attempt, "error": str(err), "next_delay_sec": round(delay, 2)},
                    level="WARNING"
                )

            @retry_with_backoff(config=self.config.retry, on_retry_callback=_on_retry)
            def _execute_reason() -> Dict[str, Any]:
                return reason(state, model=self.config.model.name)

            try:
                decision = _execute_reason()
                dur_r = (time.time() - t0) * 1000
                step_toks = self.guardrails.track_tokens(state.task, str(decision))

                self.logger.log_event(
                    "STEP", "reason", state.iteration,
                    {
                        "thought": decision.get("thought", "")[:120],
                        "action": decision.get("action"),
                        "action_input": decision.get("action_input"),
                        "final_answer": decision.get("final_answer") is not None,
                    },
                    duration_ms=dur_r,
                    tokens_used=step_toks
                )

                # Check stuck loop guardrail
                self.guardrails.check_stuck_loop(decision.get("action"), decision.get("action_input"))

            except (MalformedResponseError, Exception) as reason_err:
                dur_r = (time.time() - t0) * 1000
                if isinstance(reason_err, TokenBudgetExceededError):
                    self.logger.log_event(
                        "GUARDRAIL", "reason", state.iteration,
                        {"error": str(reason_err)},
                        level="ERROR"
                    )
                    state.done = True
                    state.final_answer = f"[GUARDRAIL: Token budget exceeded] Draft so far: {state.current_draft}"
                    break
                elif isinstance(reason_err, StuckLoopError):
                    self.logger.log_event(
                        "GUARDRAIL", "reason", state.iteration,
                        {"error": str(reason_err)},
                        level="WARNING"
                    )
                    # Break out of stuck loop by requesting readability check
                    decision = {
                        "thought": "[GUARDRAIL: Stuck loop detected] Requesting readability score to proceed.",
                        "action": "readability_score",
                        "action_input": {"text": state.current_draft},
                        "final_answer": None
                    }
                else:
                    self.logger.log_event(
                        "FALLBACK", "reason", state.iteration,
                        {"error": str(reason_err)},
                        duration_ms=dur_r,
                        level="WARNING"
                    )
                    decision = fallback_unparseable_llm(state, reason_err)

            # ── Step 3: ACT (with tool failure fallback) ───────────────────
            t0 = time.time()
            if decision.get("final_answer"):
                result = {"skipped": True}
                dur_a = 0.0
            else:
                try:
                    result = act(decision, state)
                    dur_a = (time.time() - t0) * 1000
                except Exception as tool_err:
                    dur_a = (time.time() - t0) * 1000
                    action_name = decision.get("action") or "unknown"
                    action_inp  = decision.get("action_input") or {}
                    self.logger.log_event(
                        "FALLBACK", "act", state.iteration,
                        {"tool": action_name, "error": str(tool_err)},
                        duration_ms=dur_a,
                        level="WARNING"
                    )
                    result = fallback_tool_failure(action_name, action_inp, tool_err)

            self.logger.log_event(
                "STEP", "act", state.iteration,
                {"tool": result.get("tool"), "skipped": result.get("skipped", False)},
                duration_ms=dur_a
            )

            # ── Step 4: REFLECT ────────────────────────────────────────────
            t0 = time.time()
            state = reflect(result, state, session_id=self.session_id)
            dur_ref = (time.time() - t0) * 1000

            self.logger.log_event(
                "STEP", "reflect", state.iteration,
                {
                    "done": state.done,
                    "readability": state.current_readability,
                    "remaining_count": len(state.remaining_terms),
                },
                duration_ms=dur_ref
            )

            state.iteration += 1

        self.logger.log_event(
            "END", "complete", state.iteration,
            {
                "done": state.done,
                "total_tokens_used": self.guardrails.total_tokens_used,
                "readability": state.current_readability,
            }
        )

        return state
