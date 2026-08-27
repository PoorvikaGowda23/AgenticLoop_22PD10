"""Retry engine featuring exponential backoff with random jitter."""

import random
import time
import functools
from typing import Callable, Type, Tuple, Any, Optional

from config.harness_config import RetryConfig


def compute_backoff_delay(
    attempt: int,
    initial_delay: float = 1.0,
    max_delay: float = 16.0,
    backoff_factor: float = 2.0,
    jitter_pct: float = 0.25,
) -> float:
    """Calculate exponential backoff delay with random jitter.

    Formula:
        base_delay = min(initial_delay * (backoff_factor ** attempt), max_delay)
        jitter = base_delay * uniform(-jitter_pct, +jitter_pct)
        delay = max(0.0, base_delay + jitter)

    Args:
        attempt: Zero-indexed attempt number (0 = first retry).
        initial_delay: Initial delay in seconds.
        max_delay: Maximum delay cap in seconds.
        backoff_factor: Multiplier per attempt.
        jitter_pct: Percentage variance for uniform jitter (0.25 = ±25%).

    Returns:
        Delay in seconds.
    """
    base_delay = min(initial_delay * (backoff_factor ** attempt), max_delay)
    jitter = base_delay * random.uniform(-jitter_pct, jitter_pct)
    return max(0.05, base_delay + jitter)


def retry_with_backoff(
    config: Optional[RetryConfig] = None,
    exceptions: Tuple[Type[BaseException], ...] = (Exception,),
    on_retry_callback: Optional[Callable[[int, BaseException, float], None]] = None,
) -> Callable:
    """Decorator to retry a function call with exponential backoff and jitter.

    Args:
        config: RetryConfig instance. If None, default RetryConfig is used.
        exceptions: Tuple of exception types to catch and retry on.
        on_retry_callback: Optional callback(attempt, error, delay) triggered on each retry.

    Returns:
        Decorated function.
    """
    cfg = config or RetryConfig()

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_err: Optional[BaseException] = None
            for attempt in range(cfg.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as err:
                    last_err = err
                    if attempt >= cfg.max_retries:
                        break

                    delay = compute_backoff_delay(
                        attempt=attempt,
                        initial_delay=cfg.initial_delay_sec,
                        max_delay=cfg.max_delay_sec,
                        backoff_factor=cfg.backoff_factor,
                        jitter_pct=cfg.jitter_pct,
                    )

                    if on_retry_callback:
                        on_retry_callback(attempt + 1, err, delay)

                    time.sleep(delay)

            raise last_err  # Re-raise after retries exhausted

        return wrapper

    return decorator
