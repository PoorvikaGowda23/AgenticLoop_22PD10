"""Guardrails engine: token budget tracking, iteration limits, and stuck-loop detection."""

import hashlib
from typing import Dict, Any, List, Optional, Tuple

from config.harness_config import GuardrailConfig


class TokenBudgetExceededError(Exception):
    """Raised when total token usage exceeds the configured budget."""
    pass


class StuckLoopError(Exception):
    """Raised when the agent executes the exact same action repeatedly without progress."""
    pass


def estimate_tokens(text: str) -> int:
    """Rough heuristic token estimator (~4 characters per token)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


class GuardrailsEngine:
    """Enforces runtime guardrails: token limits, iteration caps, and repetition detection."""

    def __init__(self, config: Optional[GuardrailConfig] = None):
        self.config = config or GuardrailConfig()
        self.total_tokens_used: int = 0
        self.action_history: List[Tuple[Optional[str], str]] = []  # List of (action, action_input_hash)

    def track_tokens(self, prompt_text: str, completion_text: str) -> int:
        """Track token consumption for prompt + completion.

        Args:
            prompt_text: Text sent to LLM or tool.
            completion_text: Text returned from LLM or tool.

        Returns:
            Tokens consumed in this step.

        Raises:
            TokenBudgetExceededError: If cumulative tokens exceed max_token_budget.
        """
        step_tokens = estimate_tokens(prompt_text) + estimate_tokens(completion_text)
        self.total_tokens_used += step_tokens

        if self.total_tokens_used > self.config.max_token_budget:
            raise TokenBudgetExceededError(
                f"Token budget exceeded: used {self.total_tokens_used} tokens "
                f"(limit is {self.config.max_token_budget})."
            )

        return step_tokens

    def check_stuck_loop(self, action: Optional[str], action_input: Optional[Dict[str, Any]]) -> None:
        """Detect if the agent is stuck repeating the exact same action and input.

        Args:
            action: Selected action string (or None).
            action_input: Action input dictionary.

        Raises:
            StuckLoopError: If the exact same action+input is executed max_repeated_actions times in a row.
        """
        if action is None:
            return  # Skip checks for null actions (e.g. memory reuse or final answer)

        input_str = str(sorted((action_input or {}).items()))
        input_hash = hashlib.md5(input_str.encode("utf-8")).hexdigest()

        pair = (action, input_hash)
        self.action_history.append(pair)

        # Check trailing window of size max_repeated_actions
        k = self.config.max_repeated_actions
        if len(self.action_history) >= k:
            recent_pairs = self.action_history[-k:]
            if all(p == pair for p in recent_pairs):
                raise StuckLoopError(
                    f"Stuck loop detected: action '{action}' with input {action_input} "
                    f"was executed {k} times consecutively without state progression."
                )

    def check_iteration_cap(self, current_iteration: int) -> bool:
        """Check if iteration count has reached or exceeded max_iterations.

        Args:
            current_iteration: Current iteration index.

        Returns:
            True if iteration cap reached, False otherwise.
        """
        return current_iteration >= self.config.max_iterations
