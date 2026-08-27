# Harness Engineering — Production Scaffolding Document

## 1. Overview & Architecture

To elevate the core Agentic Loop (`perceive` $\rightarrow$ `reason` $\rightarrow$ `act` $\rightarrow$ `reflect`) to a production-grade, unsupervised system, we designed a zero-dependency **Harness Scaffolding Module**.

The harness wraps the loop execution, providing automated retry mechanisms, explicit fallback handling, structured JSONL logging, token budgeting, and stuck-loop detection.

```
                    ┌───────────────────────────────────────────┐
                    │               Harness Engine              │
                    │        (Config Loader & Guardrails)       │
                    └─────────────────────┬─────────────────────┘
                                          │
            ┌─────────────────────────────┴─────────────────────────────┐
            ▼                                                           ▼
 ┌─────────────────────┐                                     ┌─────────────────────┐
 │  Retry Engine       │                                     │ Structured Logger   │
 │ (Backoff + Jitter)  │                                     │(JSONL Trace Log)    │
 └──────────┬──────────┘                                     └──────────┬──────────┘
            │                                                           │
            ▼                                                           ▼
 ┌─────────────────────────────────────────────────────────────────────────────────┐
 │                   Core Agent Loop (perceive-reason-act-reflect)                 │
 └─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Engineering Decisions & Defense Matrix

| Engineering Area | Implementation | Failure Mode Defended Against |
|---|---|---|
| **1. Retry Engine** | `harness/retry.py` (`@retry_with_backoff`) | **Rate limits (HTTP 429), timeouts, and transient API network drops**. Applies exponential backoff ($2^{\text{attempt}}$) with $\pm 25\%$ uniform random jitter up to 4 retries. |
| **2. Unparseable LLM Fallback** | `harness/fallbacks.py` (`fallback_unparseable_llm`) | **Malformed JSON or schema invalidity**. Intercepts parsing errors after retries and generates a fallback `jargon_lookup` action for remaining terms using deterministic rules. |
| **3. Tool Failure Fallback** | `harness/fallbacks.py` (`fallback_tool_failure`) | **Exceptions raised during tool execution**. Returns a structured observation marked with error status, allowing `reflect()` to continue without crashing. |
| **4. Iteration Cap Fallback** | `harness/fallbacks.py` (`fallback_iteration_cap`) | **Infinite loop / divergence**. Safely marks `done=True` at `max_iterations` and preserves the best intermediate draft achieved so far. |
| **5. Memory Failure Fallback** | `harness/fallbacks.py` (`fallback_memory_failure`) | **SQLite database lock / disk read failure**. Degrades gracefully to an empty context, allowing the agent loop to continue without persistence. |
| **6. Token Guardrail** | `harness/guardrails.py` (`TokenBudgetExceededError`) | **Uncontrolled API cost / token runaway**. Tracks cumulative tokens per session and terminates loop safely when exceeding `max_token_budget` (default 15,000 tokens). |
| **7. Stuck Loop Guardrail** | `harness/guardrails.py` (`StuckLoopError`) | **Repetitive action loops**. Detects when the exact same action and parameters are executed 3 times in a row, injecting a recovery directive to force progress. |
| **8. Observability** | `harness/logger.py` (`StructuredLogger`) | **Unobservable execution / difficult debugging**. Logs newline-delimited JSON (`.jsonl`) entries per step with millisecond timing (`duration_ms`), token counts, inputs, and outputs. |

---

## 3. Configuration Management

All harness parameters are completely decoupled from core loop code and configurable via `config/default_config.json` or `HarnessConfig` dataclasses:

```json
{
  "model": {
    "name": "llama-3.3-70b-versatile",
    "temperature": 0.2
  },
  "retry": {
    "max_retries": 4,
    "initial_delay_sec": 1.0,
    "max_delay_sec": 16.0,
    "backoff_factor": 2.0,
    "jitter_pct": 0.25
  },
  "guardrails": {
    "max_iterations": 10,
    "max_token_budget": 15000,
    "max_repeated_actions": 3
  },
  "memory": {
    "db_path": "memory.db",
    "use_wal_mode": true
  },
  "logging": {
    "log_level": "INFO",
    "log_dir": "logs",
    "console_output": true
  }
}
```

---

## 4. Verification & Testing

The harness module is verified by automated tests in `tests/test_harness.py`:
- `test_compute_backoff_delay_bounds`: Verifies exponential calculation and jitter bounds.
- `test_retry_decorator_succeeds_on_retry`: Verifies recovery on transient errors.
- `test_fallback_unparseable_llm_*`: Verifies fallback decision generation for bad LLM output.
- `test_guardrails_token_budget_exceeded`: Verifies token budget cap enforcement.
- `test_guardrails_stuck_loop_detection`: Verifies detection of repeated actions.
