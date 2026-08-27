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
    session_id: str = "",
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
                    If empty, a UTC timestamp string is auto-generated.

    Returns:
        Final updated LoopState object.
    """
    # Derive a session_id from a UTC timestamp if caller did not supply one
    if not session_id:
        session_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    state = LoopState(
        task=task,
        target_readability=target_readability,
        max_iterations=max_iterations or 999  # temporary; will be overwritten after perceive
    )

    dynamic_cap_set = False

    while not state.done and state.iteration < state.max_iterations:
        # Step 1: PERCEIVE
        state = perceive(state)

        # Set dynamic iteration cap after the first perceive (when we know term count)
        if not dynamic_cap_set:
            if max_iterations is None:
                term_count = len(state.remaining_terms)
                chunk_count = (term_count + 4) // 5  # math.ceil(term_count / 5)
                state.max_iterations = max(4, chunk_count * 2 + 3)
                print(f"[loop] Detected {term_count} term(s) ({chunk_count} chunk(s) of <=5). Dynamic cap set to {state.max_iterations} iterations.")
            dynamic_cap_set = True

        # Step 2: REASON
        decision = reason(state, model=model)

        # Step 3: ACT (skip act if reason returned a final_answer)
        if decision.get("final_answer"):
            result = {"skipped": True}
        else:
            result = act(decision, state)

        # Step 4: REFLECT — pass session_id so each resolved term is saved to SQLite
        state = reflect(result, state, session_id=session_id)

        # Increment iteration count after each full pass
        state.iteration += 1

    # If loop exits without state.done being True, apply fallback answer
    if not state.done:
        state.final_answer = f"Max iterations reached ({state.max_iterations}). Current draft: {state.current_draft}"

    return state


if __name__ == "__main__":
    from datetime import datetime

    print("==================================================================")
    print("            DEMO: AGENTIC LOOP (PERCEIVE-REASON-ACT-REFLECT)      ")
    print("==================================================================")
    print(f"Input Task: \"{DEMO_PASSAGE}\"\n")

    if not os.getenv("GROQ_API_KEY"):
        print("[WARNING] GROQ_API_KEY is missing from environment. Set it in .env file.")
    else:
        final_state = run_loop(DEMO_PASSAGE, target_readability=8.0)

        # ── Create outputs/ directory ──────────────────────────────────────
        output_dir = root_dir / "outputs"
        output_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # ── 1. Save structured JSON trace ──────────────────────────────────
        json_path = output_dir / f"trace_{timestamp}.json"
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

        # ── 2. Save human-readable report ──────────────────────────────────
        report_path = output_dir / f"report_{timestamp}.txt"
        with open(report_path, "w", encoding="utf-8") as rf:
            rf.write("==================================================================\n")
            rf.write("         AGENTIC LOOP — JARGON SIMPLIFIER REPORT\n")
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

        # ── 3. Print brief summary to terminal ─────────────────────────────
        print(f"[OK] JSON trace saved  -> {json_path}")
        print(f"[OK] Report saved      -> {report_path}")
        print("\n--- FINAL SIMPLIFIED OUTPUT ---")
        print(final_state.final_answer)
        print("------------------------------------------------------------------")
        print(f"Total Iterations : {final_state.iteration}")
        print(f"Done Status      : {final_state.done}")
        print(f"Readability      : {final_state.current_readability} (Target <= {final_state.target_readability})")
        print("==================================================================")

        # ── 4. Print memory glossary summary ───────────────────────────────
        from memory.memory_store import get_memory_store
        session_id_used = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        memory = get_memory_store()
        glossary = memory.recall_all(session_id_used)
        if glossary:
            print("\n--- MEMORY GLOSSARY (persisted this session) ---")
            for t, data in glossary.items():
                print(f"  [{data['iteration_first_seen']}] {t}: {data['definition'][:80]}...")
        else:
            print("\n[memory] Terms are stored under the auto-generated session_id (see JSON trace).")
