"""LoopState schema for tracking state across the agentic loop iterations."""

from datetime import datetime, timezone
from typing import Any, Optional
# pyrefly: ignore [missing-import]
from pydantic import BaseModel, Field, field_validator


class LoopState(BaseModel):
    """Pydantic state container for the jargon-simplification agentic loop."""

    model_config = {"validate_assignment": True}

    task: str = Field(..., description="The raw technical passage to simplify.")
    iteration: int = Field(default=0, description="Current iteration index.")
    max_iterations: int = Field(default=8, description="Maximum allowed loop iterations.")
    remaining_terms: list[str] = Field(default_factory=list, description="List of jargon terms awaiting simplification.")
    current_draft: str = Field(default="", description="Current rewritten simplified draft of the passage.")
    target_readability: float = Field(default=8.0, description="Target Flesch-Kincaid grade level (must be > 0).")
    current_readability: Optional[float] = Field(default=None, description="Calculated Flesch-Kincaid grade level for current draft.")
    history: list[dict] = Field(default_factory=list, description="Timestamped history of executed steps.")
    memory_context: dict = Field(default_factory=dict, description="Context retrieved from memory store.")
    reflection_summary: str = Field(default="", description="Critique summary produced by reflect().")
    last_action: Optional[dict] = Field(default=None, description="The decision made by the last reason() step.")
    last_result: Optional[Any] = Field(default=None, description="The output produced by the last act() step.")
    done: bool = Field(default=False, description="Flag indicating if the goal has been achieved or loop should terminate.")
    final_answer: Optional[str] = Field(default=None, description="Final simplified passage output.")

    @field_validator("target_readability")
    @classmethod
    def validate_target_readability(cls, v: float) -> float:
        """Validate that target_readability is strictly greater than 0."""
        if v <= 0:
            raise ValueError("target_readability must be greater than 0")
        return v

    def log_step(self, step_name: str, data: dict) -> None:
        """Append a timestamped record of a cognitive step execution to history.

        Args:
            step_name: The name of the cognitive step (e.g., 'PERCEIVE', 'REASON', 'ACT', 'REFLECT').
            data: Additional metadata dictionary describing the step execution.
        """
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "step": step_name,
            "iteration": self.iteration,
            **data
        }
        self.history.append(entry)
