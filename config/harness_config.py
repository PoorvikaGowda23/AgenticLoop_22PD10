"""Configuration data models and loader for the agent harness."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class ModelConfig:
    """Model provider configuration.

    Default values below are intentionally minimal — the real defaults
    are defined in config/default_config.json and loaded by load_config().
    To switch models or change the fallback order, edit that JSON file only.
    """
    name: str = "qwen/qwen3.6-27b"
    temperature: float = 0.2
    candidate_models: List[str] = field(default_factory=lambda: [
        "qwen/qwen3.6-27b",
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b"
    ])


@dataclass
class RetryConfig:
    max_retries: int = 4
    initial_delay_sec: float = 1.0
    max_delay_sec: float = 16.0
    backoff_factor: float = 2.0
    jitter_pct: float = 0.25


@dataclass
class GuardrailConfig:
    max_iterations: int = 10
    max_token_budget: int = 15000
    max_repeated_actions: int = 3


@dataclass
class MemoryConfig:
    db_path: str = "memory.db"
    use_wal_mode: bool = True
    fallback_to_in_memory_on_error: bool = True


@dataclass
class LoggingConfig:
    log_level: str = "INFO"
    log_dir: str = "logs"
    console_output: bool = True


@dataclass
class HarnessConfig:
    model: ModelConfig = field(default_factory=ModelConfig)
    retry: RetryConfig = field(default_factory=RetryConfig)
    guardrails: GuardrailConfig = field(default_factory=GuardrailConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def load_config(config_path: Optional[str] = None) -> HarnessConfig:
    """Load HarnessConfig from a JSON file, with env var overrides.

    Args:
        config_path: Path to config JSON file. Defaults to config/default_config.json
                     relative to project root if None.

    Returns:
        HarnessConfig instance.
    """
    if config_path is None:
        root_dir = Path(__file__).resolve().parent.parent
        config_path = str(root_dir / "config" / "default_config.json")

    p = Path(config_path)
    data = {}
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)

    model_data = data.get("model", {})
    retry_data = data.get("retry", {})
    guard_data = data.get("guardrails", {})
    mem_data   = data.get("memory", {})
    log_data   = data.get("logging", {})

    # Environment variable overrides
    if os.getenv("GROQ_MODEL"):
        model_data["name"] = os.getenv("GROQ_MODEL")

    return HarnessConfig(
        model=ModelConfig(**model_data) if model_data else ModelConfig(),
        retry=RetryConfig(**retry_data) if retry_data else RetryConfig(),
        guardrails=GuardrailConfig(**guard_data) if guard_data else GuardrailConfig(),
        memory=MemoryConfig(**mem_data) if mem_data else MemoryConfig(),
        logging=LoggingConfig(**log_data) if log_data else LoggingConfig(),
    )
