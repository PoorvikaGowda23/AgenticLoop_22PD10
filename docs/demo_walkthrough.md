# Milestone 1 — Demo Walkthrough Guide

> **Project**: Agentic Loop — Technical Jargon Simplifier
> **File**: `docs/demo_walkthrough.md`
> **Purpose**: Step-by-step explanation order for presenting the end-to-end demo.

---

## 🎯 What You are Demonstrating

An **autonomous agentic loop** that reads a dense technical sentence and simplifies it — one jargon term at a time — by deciding *what to look up*, *calling the right tool*, *evaluating the result*, and *looping back* until the text is readable for a non-technical audience.

---

## Step 1 — Start with the Problem (30 seconds)

**Say this:**
> *"Given a dense technical sentence, how can an agent automatically simplify it — deciding term by term what to explain — without any human guidance?"*

**Show the raw input passage:**

```
"The API has high latency because synchronous calls block the event loop,
 reducing throughput. This can cause request coalescing issues under load."
```

**Point out** that this sentence:
- Has **6 jargon terms** a general reader won't understand.
- Has a **Flesch-Kincaid Grade Level of ~16** (post-graduate difficulty).
- Our target is **Grade Level <= 8.0** (readable by a 14-year-old).

---

## Step 2 — Explain the PRAR Architecture (1-2 minutes)

Show this loop flow:

```
+-------------------------------------------------------------+
|                                                             |
|   +----------+    +----------+    +------+    +---------+  |
|   | PERCEIVE |───>|  REASON  |───>| ACT  |───>| REFLECT |  |
|   +----------+    +----------+    +------+    +----+----+  |
|        ^                                           |        |
|        +───────────────────────────────────────────+        |
|                   (loops back until done)                   |
+-------------------------------------------------------------+
```

**Each step has ONE job:**

| Step | File | Single Responsibility |
| :--- | :--- | :--- |
| **Perceive** | `agent/perceive.py` | Scans text and lists all jargon terms to explain |
| **Reason** | `agent/reason.py` | Asks the Groq LLM "what should I do next?" |
| **Act** | `agent/act.py` | Mechanically executes whatever Reason decided |
| **Reflect** | `agent/reflect.py` | Evaluates the result and checks if we are done |

> **Key rule**: Only `reason()` ever calls the LLM to make decisions. `perceive()` and `reflect()` are fully deterministic.

---

## Step 3 — Walk Through 3 Iterations from the Trace (Core of the Demo)

Open the trace file from the `outputs/` folder:
```
outputs/trace_YYYYMMDD_HHMMSS.json
```

### Iteration 0 to 1 — First Full PRAR Cycle

**What happened:**

```
PERCEIVE  → remaining_terms: ["api", "latency", "synchronous", "event loop", "throughput", "request coalescing"]
REASON    → thought: "I will start by looking up 'api'"
            action: "jargon_lookup",  action_input: {"term": "api"}
ACT       → tool: "jargon_lookup"
            output: "An API (Application Programming Interface) is a digital
                     messenger that allows different software applications to
                     communicate and share data with each other."
            error: null
REFLECT   → "api" removed from remaining_terms
            draft updated: "The api (An API...) has high latency..."
            reflection_summary: "Remaining: ['latency', 'synchronous', ...]"
```

**What to highlight:**
- The full **Perceive to Reason to Act to Reflect** cycle completed in one iteration.
- `jargon_lookup("api")` hit the **seed dictionary instantly** — no API cost.
- `reflect()` automatically updated the draft and fed `reflection_summary` back for the next cycle.

---

### Iteration 1 to 2 — Loop Continuity

**What happened:**

```
PERCEIVE  → carries forward remaining_terms from reflect (no re-scan)
REASON    → thought: "The next term is 'latency'. I will look up its definition."
            action: "jargon_lookup",  action_input: {"term": "latency"}
ACT       → output: "Latency is the delay or waiting time between sending a
                     request and receiving a response over a network."
REFLECT   → "latency" removed, draft updated
```

**What to highlight:**
- `perceive()` on iteration > 0 just **carries forward** remaining terms — no duplicate scanning.
- The `reflection_summary` written by the previous `reflect()` is what guided this `reason()` call.
- This shows the **feedback loop** — reflect output becomes reason input.

---

### Iteration 5 to 6 — LLM Fallback for Unknown Term (Key Demo Point)

**What happened:**

```
PERCEIVE  → remaining_terms: ["request coalescing"]
REASON    → thought: "I need to define 'request coalescing'."
            action: "jargon_lookup",  action_input: {"term": "request coalescing"}
ACT       → jargon_lookup("request coalescing")
              → not in seed dictionary
              → falls back to Groq API (llama-3.1-8b-instant)
              → output: "Request coalescing refers to combining multiple
                         simultaneous requests into a single operation to
                         reduce redundant work and improve efficiency."
REFLECT   → "request coalescing" removed, draft updated
```

**What to highlight:**
- `"request coalescing"` is **not** in the seed dictionary — this is intentional.
- The handler automatically falls back to the **Groq LLM** for an unknown term.
- This proves the system handles **open-ended jargon** beyond the curated list.
- After this, `remaining_terms` is empty and the loop calls `readability_score`.

---

## Step 4 — Show the Tool System (30 seconds)

Open `tools/registry.py` and `tools/handlers.py`.

**Three tools are registered:**

| Tool | Backed by | Cost |
| :--- | :--- | :--- |
| `jargon_lookup` | Seed dict → Groq LLM fallback | Free for seed terms; API for fallback |
| `generate_analogy` | Groq LLM | API call |
| `readability_score` | Pure Python formula | Free — no API call |

**Show the Flesch-Kincaid formula** in `readability_score()`:
```python
grade = 0.39 * (words/sentences) + 11.8 * (syllables/words) - 15.59
```

---

## Step 5 — Show the Output Files (30 seconds)

Open the `outputs/` folder. Every run produces two files:

```
outputs/
├── trace_YYYYMMDD_HHMMSS.json    ← Structured JSON: full step-by-step history
└── report_YYYYMMDD_HHMMSS.txt   ← Human-readable: original → simplified passage
```

**Open `report_*.txt`** and show:
- **Original passage** at the top.
- **Final simplified output** below it.
- **Total iterations** and readability score.

This is your primary evidence that the loop ran **multiple complete PRAR cycles**.

---

## Step 6 — Highlight Agentic Patterns Used (30 seconds)

### ReAct (Reasoning + Acting)
Every `reason()` step produces a visible **Thought** before choosing an **Action**:
```json
"thought": "I need to simplify the remaining term 'event loop'. I will look up its definition.",
"action": "jargon_lookup"
```
This matches the **ReAct** pattern: the agent reasons out loud, then acts.

### Reflexion (Self-Evaluation)
Every `reflect()` step produces a `reflection_summary`:
```
"Remaining terms: ['request coalescing']. Readability: unassessed (Target <= 8.0)."
```
This is fed back into the next `reason()` call — the agent **evaluates its own progress** each cycle.

---

## Milestone 1 Completion Checklist

| Requirement | Status | Evidence |
| :--- | :---: | :--- |
| 4-step agentic loop (Perceive/Reason/Act/Reflect) | Done | `agent/` directory |
| At least 2-3 loop iterations demonstrated | Done | `outputs/trace_*.json` (8 iterations logged) |
| At least 2 tools with schemas and handlers | Done | `tools/registry.py` + `tools/handlers.py` (3 tools) |
| Prompt template for LLM reasoning | Done | `prompts/reason_system.txt` |
| Reflect feeds back into next Perceive | Done | `reflection_summary` field in `LoopState` |
| Loop terminates on completion or max iterations | Done | `state.done` flag + `max_iterations=8` cap |
| Framework-free (native Python 3.10+) | Done | No LangChain/AutoGen/CrewAI imports |

---

## Key Files Reference

| File | Purpose |
| :--- | :--- |
| `agent/loop.py` | Orchestrator — `run_loop()` function |
| `agent/state.py` | Shared `LoopState` Pydantic model |
| `agent/perceive.py` | Step 1: Jargon detection |
| `agent/reason.py` | Step 2: Groq LLM ReAct reasoning |
| `agent/act.py` | Step 3: Tool execution |
| `agent/reflect.py` | Step 4: Evaluation and completion check |
| `tools/registry.py` | Tool schemas and TOOLS registry |
| `tools/handlers.py` | Tool implementations (seed dict + LLM fallback) |
| `prompts/reason_system.txt` | System prompt for `reason()` |
| `outputs/trace_*.json` | Auto-generated run trace (JSON) |
| `outputs/report_*.txt` | Auto-generated human-readable report |
