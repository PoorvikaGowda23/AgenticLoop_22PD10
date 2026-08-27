"""Structured JSONL Logger and console progress reporting."""

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional

from config.harness_config import LoggingConfig


class StructuredLogger:
    """Structured JSONL logger capturing timestamps, durations, tokens, and step details."""

    def __init__(self, config: Optional[LoggingConfig] = None, session_id: str = "default_session"):
        self.config = config or LoggingConfig()
        self.session_id = session_id

        root_dir = Path(__file__).resolve().parent.parent
        self.log_dir = root_dir / self.config.log_dir
        self.log_dir.mkdir(exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.log_file = self.log_dir / f"harness_{session_id}_{timestamp}.jsonl"

    def log_event(
        self,
        event_type: str,
        step: str,
        iteration: int,
        details: Dict[str, Any],
        duration_ms: Optional[float] = None,
        tokens_used: int = 0,
        level: str = "INFO",
    ) -> Dict[str, Any]:
        """Record a structured JSONL log entry and print formatted console badge.

        Args:
            event_type: Category of event (e.g. 'STEP', 'RETRY', 'FALLBACK', 'GUARDRAIL').
            step: Loop step ('perceive', 'reason', 'act', 'reflect').
            iteration: Iteration index.
            details: Contextual details dictionary.
            duration_ms: Step duration in milliseconds.
            tokens_used: Estimated token count for this event.
            level: Log level string ('INFO', 'WARNING', 'ERROR').

        Returns:
            The logged event dictionary.
        """
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": self.session_id,
            "level": level,
            "event_type": event_type,
            "step": step,
            "iteration": iteration,
            "duration_ms": round(duration_ms, 2) if duration_ms is not None else None,
            "tokens_used": tokens_used,
            "details": details,
        }

        # Write to JSONL log file
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, default=str, ensure_ascii=False) + "\n")
        except Exception as e:
            sys.stderr.write(f"[StructuredLogger Error] Failed to write log: {e}\n")

        # Optional console output
        if self.config.console_output:
            badge = f"[{event_type}]"
            dur_str = f" ({duration_ms:.1f}ms)" if duration_ms is not None else ""
            tok_str = f" [{tokens_used} tok]" if tokens_used > 0 else ""
            print(f"  {badge:<12} iter={iteration} step={step}{dur_str}{tok_str}")

        return payload
