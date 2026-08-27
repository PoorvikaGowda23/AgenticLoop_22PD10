"""Orchestrator for the Core Agentic Loop: Perceive -> Reason -> Act -> Reflect."""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from pprint import pprint
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv

# Ensure root workspace directory is in sys.path when script is executed directly
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agent.state import LoopState
from agent.perceive import perceive
from agent.reason import reason
from agent.act import act
from agent.reflect import reflect

load_dotenv()


# Primary demo passage (contains 'request coalescing' outside the seed dict to trigger LLM fallback in jargon_lookup)
# DEMO_PASSAGE = (
#     "The API has high latency because synchronous calls block the event loop, "
#     "reducing throughput. This can cause request coalescing issues under load."
# )

DEMO_PASSAGE = (
    "The microservices architecture suffers from severe memory contention and thread starvation"
    "because synchronous database calls bypass the distributed cache. This reduces overall throughput "
    "and increases endpoint latency across the API, causing network invalidation under heavy load."
)


def run_loop(
    task: str,
    target_readability: float = 8.0,
    max_iterations: int | None = None,
    model: str = "llama-3.3-70b-versatile",
    session_id: str = "default_session",
) -> LoopState:
    """Runs the 4-step agentic loop until completion or a dynamic iteration cap.

    Loop Execution Sequence per iteration:
      1. perceive(state): Scans current_draft for jargon terms each cycle.
      2. reason(state, model): ReAct decision via Groq LLM.
      3. act(decision, state): Executes tool action (skipped if final_answer produced).
      4. reflect(result, state): Updates draft/metrics & evaluates completion.

    The iteration cap is dynamic when max_iterations is None:
      cap = 2 × (number of detected terms) + 3
    This ensures simple passages (1-2 terms) stop early, while complex ones
    get enough room to converge. The +3 buffer covers: readability scoring,
    a potential rewrite pass, and one final_answer step.

    Args:
        task: The raw technical passage to simplify.
        target_readability: Maximum target Flesch-Kincaid grade level (default 8.0).
        max_iterations: Hard cap on iterations. If None, computed dynamically from
                        the number of detected jargon terms.
        model: Reasoning model name (default llama-3.3-70b-versatile).
        session_id: Logical session identifier for SQLite memory persistence.
                    Defaults to "default_session" so repeated calls without an
                    explicit session_id still share the same memory pool.

    Returns:
        Final updated LoopState object.
    """
    from harness.engine import HarnessEngine
    engine = HarnessEngine(session_id=session_id)
    return engine.run(
        task=task,
        target_readability=target_readability,
        max_iterations=max_iterations,
    )


# ── Second passage reuses 'api', 'latency', 'cache' from the first run ──────
DEMO_PASSAGE_2 = (
    "High API latency is often caused by cache misses, where the system must "
    "fetch data from slower storage instead of the fast cache layer, "
    "increasing endpoint response times and reducing overall throughput."
)


def _save_run_outputs(final_state: LoopState, label: str) -> None:
    """Save JSON trace + human-readable report for a single run."""
    output_dir = root_dir / "outputs"
    output_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = output_dir / f"trace_{label}_{timestamp}.json"
    trace_payload = {
        "task": final_state.task,
        "final_answer": final_state.final_answer,
        "done": final_state.done,
        "total_iterations": final_state.iteration,
        "current_readability": final_state.current_readability,
        "target_readability": final_state.target_readability,
        "history": final_state.history,
    }
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(trace_payload, jf, indent=2, ensure_ascii=False, default=str)

    report_path = output_dir / f"report_{label}_{timestamp}.txt"
    with open(report_path, "w", encoding="utf-8") as rf:
        rf.write("==================================================================\n")
        rf.write(f"         AGENTIC LOOP — {label.upper()} REPORT\n")
        rf.write("==================================================================\n")
        rf.write(f"Run Timestamp : {timestamp}\n")
        rf.write(f"Done Status   : {final_state.done}\n")
        rf.write(f"Total Iters   : {final_state.iteration}\n")
        rf.write(f"Readability   : {final_state.current_readability} "
                 f"(Target <= {final_state.target_readability})\n")
        rf.write("\n--- ORIGINAL PASSAGE ---\n")
        rf.write(final_state.task + "\n")
        rf.write("\n--- FINAL SIMPLIFIED OUTPUT ---\n")
        rf.write((final_state.final_answer or "No final answer produced.") + "\n")
        rf.write("\n==================================================================\n")
        rf.write("                     STEP HISTORY TRACE\n")
        rf.write("==================================================================\n")
        for idx, entry in enumerate(final_state.history, 1):
            rf.write(f"\n[{idx}] Step: {entry.get('step')} | {entry.get('timestamp')}\n")
            details = {k: v for k, v in entry.items() if k not in ("timestamp", "step")}
            for k, v in details.items():
                rf.write(f"    {k}: {v}\n")

    print(f"[OK] JSON trace saved  -> {json_path}")
    print(f"[OK] Report saved      -> {report_path}")


if __name__ == "__main__":
    from memory.memory_store import get_memory_store

    SESSION = "demo_session_1"   # fixed name — shared across both runs below

    if not os.getenv("GROQ_API_KEY"):
        print("[WARNING] GROQ_API_KEY is missing from environment. Set it in .env file.")
    else:
        # ════════════════════════════════════════════════════════════════════
        # RUN 1 — fresh passage, all terms new, memory empty for this session
        # ════════════════════════════════════════════════════════════════════
        print("==================================================================")
        print("  RUN 1 — Fresh passage  |  session_id = demo_session_1")
        print("==================================================================")
        print(f"Input: \"{DEMO_PASSAGE}\"\n")

        state1 = run_loop(task=DEMO_PASSAGE, target_readability=8.0, session_id=SESSION)
        _save_run_outputs(state1, label="run1")

        print("\n--- FINAL SIMPLIFIED OUTPUT (Run 1) ---")
        print(state1.final_answer)
        print("------------------------------------------------------------------")
        print(f"Total Iterations : {state1.iteration}")
        print(f"Done Status      : {state1.done}")
        print(f"Readability      : {state1.current_readability} (Target <= {state1.target_readability})")
        print("==================================================================")

        # Show what was persisted to SQLite after Run 1
        memory = get_memory_store()
        glossary_after_run1 = memory.recall_all(SESSION)
        print(f"\n[memory] {len(glossary_after_run1)} term(s) now stored under session '{SESSION}':")
        for t, data in glossary_after_run1.items():
            defn_preview = data['definition'][:70] + ("..." if len(data['definition']) > 70 else "")
            print(f"  iter={data['iteration_first_seen']}  {t}: {defn_preview}")

        # ════════════════════════════════════════════════════════════════════
        # RUN 2 — different passage, same session_id
        #          'api', 'latency', 'cache', 'throughput', 'endpoint' all
        #          appear again — perceive() will flag them as memory_hits
        #          and reason() should reuse stored definitions (no LLM lookup)
        # ════════════════════════════════════════════════════════════════════
        print("\n")
        print("==================================================================")
        print("  RUN 2 — Passage reuses known terms  |  session_id = demo_session_1")
        print("==================================================================")
        print(f"Input: \"{DEMO_PASSAGE_2}\"\n")

        # ── Show memory_context BEFORE run 2 starts (proves cross-run recall) ──
        from agent.state import LoopState as _LS
        from agent.perceive import perceive as _perceive
        probe_state = _LS(task=DEMO_PASSAGE_2)
        probe_state = _perceive(probe_state, session_id=SESSION)
        probe_log = probe_state.history[-1]
        print("[memory] state.memory_context at START of Run 2 (before any LLM call):")
        known = probe_state.memory_context.get("_known_terms", [])
        print(f"  _known_terms  : {known}")
        print(f"  memory_hits   : {probe_log['memory_hits']}")
        print(f"  fresh_terms   : {probe_log['fresh_terms']}")
        print()
        for term in probe_log["memory_hits"]:
            entry = probe_state.memory_context.get(term, {})
            defn_preview = entry.get("definition", "")[:70]
            print(f"    RECALLED  {term}: {defn_preview}...")
        if probe_log["fresh_terms"]:
            print(f"  Terms needing LLM lookup: {probe_log['fresh_terms']}")
        print()

        state2 = run_loop(task=DEMO_PASSAGE_2, target_readability=8.0, session_id=SESSION)
        _save_run_outputs(state2, label="run2")

        print("\n--- FINAL SIMPLIFIED OUTPUT (Run 2) ---")
        print(state2.final_answer)
        print("------------------------------------------------------------------")
        print(f"Total Iterations : {state2.iteration}")
        print(f"Done Status      : {state2.done}")
        print(f"Readability      : {state2.current_readability} (Target <= {state2.target_readability})")
        print("==================================================================")

        # Final combined glossary
        glossary_final = memory.recall_all(SESSION)
        print(f"\n[memory] Combined glossary after both runs ({len(glossary_final)} terms total):")
        for t, data in glossary_final.items():
            defn_preview = data['definition'][:70] + ("..." if len(data['definition']) > 70 else "")
            print(f"  iter={data['iteration_first_seen']}  {t}: {defn_preview}")
