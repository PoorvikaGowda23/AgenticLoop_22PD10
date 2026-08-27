# 🤖 AgenticLoop — Autonomous Technical Jargon Simplifier

An agentic AI system built on the **ReAct (Perceive → Reason → Act → Reflect)** framework that automatically extracts, defines, and simplifies complex technical jargon for non-technical readers.

Featuring a **fast-path SQLite memory store**, an **engineering harness** with retry/guardrail protections, and a sleek **interactive glassmorphism web UI with popover tooltips**.

---

## 🏗️ Overall Architecture & Dataflow

The system operates as an autonomous multi-stage state machine backed by a resilient harness and persistent memory:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            FRONTEND (HTML5 + CSS3 + JS)                         │
│  - Non-overlapping interval highlighter  - Glassmorphic hover tooltips          │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ HTTP REST / JSON API
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            FASTAPI SERVER (server.py)                           │
│  - API Endpoints: /api/simplify, /api/memory, /api/history                      │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Wraps Execution
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        ENGINEERING HARNESS (harness/)                           │
│  - harness/engine.py: Hard loop iteration cap (Max 5 iters)                     │
│  - harness/retry.py: Exponential backoff retries with random jitter             │
│  - harness/guardrails.py: Structural JSON schema validation                     │
│  - harness/logger.py: JSONL execution trace logger                              │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Controls State Loop
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         REACT AGENT ENGINE (agent/)                             │
│                                                                                 │
│   ┌────────────────┐      ┌────────────────┐      ┌────────────────┐           │
│   │ 1. PERCEIVE    │─────▶│   2. REASON    │─────▶│    3. ACT      │           │
│   │ (Extract terms │      │ (Plan tool     │      │ (Run tools &   │           │
│   │ & Memory check)│      │  invocations)  │      │  Save memory)  │           │
│   └───────┬────────┘      └────────────────┘      └────────┬───────┘           │
│           │ Fast-Path Exit                                 │                   │
│           │ (All memory hits)                              ▼                   │
│           │                                       ┌────────────────┐           │
│           └──────────────────────────────────────▶│  4. REFLECT    │           │
│                                                   │ (Verify output)│           │
│                                                   └────────────────┘           │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │ Read / Write Glossary
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      PERSISTENT MEMORY LAYER (memory/)                          │
│  - memory/memory_store.py: SQLite DB (memory.db) with WAL mode                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🔄 Detailed 4-Step ReAct Execution Flow

1. **Perceive Step ([`agent/perceive.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/agent/perceive.py))**:
   * Scans text using a 4-tier pipeline: (1) Seed Dictionary matching, (2) Compound phrase regex matcher, (3) SQLite session memory lookup, and (4) Zero-shot LLM extractor.
   * **Fast-Path Memory Exit:** If *all* terms exist in SQLite memory, `perceive.py` immediately inlines their definitions and sets `state.done = True`, **bypassing all LLM reasoning steps entirely**.
2. **Reason Step ([`agent/reason.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/agent/reason.py))**: 
   * Formats system prompts ([`prompts/reason_system.txt`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/prompts/reason_system.txt)) with memory context and queries the LLM to generate thought traces and select tool invocations (`define_term`, `add_analogy`).
3. **Act Step ([`agent/act.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/agent/act.py))**: 
   * Dispatches tool executions defined in [`tools/registry.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/tools/registry.py) & [`tools/handlers.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/tools/handlers.py). Automatically persists resolved terms into SQLite (`memory.db`).
4. **Reflect Step ([`agent/reflect.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/agent/reflect.py))**: 
   * Evaluates text readability and unsimplified terms. If terms remain, queues another loop iteration; if complete, sets `state.done = True`.

---

## 🧠 Memory Subsystem & Fast-Path Optimization

* **Storage Engine:** SQLite 3 database ([`memory/memory_store.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/memory/memory_store.py)) operating in WAL (Write-Ahead Logging) mode.
* **Latency Benchmark:**
  * **First Run (LLM ReAct Loop):** ~3,200 ms
  * **Subsequent Run (Memory Hit Fast-Path):** **< 80 ms** (>95% Latency Speedup, 0 API Tokens used).

---

## 🛡️ Production Engineering Harness & Safety

Built inside [`harness/`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/), the harness protects the application against production failure modes:

| Failure Mode Defended Against | Module | Implementation Mechanism |
| :--- | :--- | :--- |
| **LLM Rate Limits (HTTP 429)** | [`harness/retry.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/retry.py) | Exponential backoff ($1\text{s} \rightarrow 2\text{s} \rightarrow 4\text{s} \rightarrow 8\text{s}$) with $\pm 25\%$ random jitter. |
| **Infinite Execution Loops** | [`harness/engine.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/engine.py), [`harness/fallbacks.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/fallbacks.py) | Hard iteration cap (`max_iterations = 5`). Triggers graceful fallback output on cap hit. |
| **Malformed LLM Output** | [`harness/guardrails.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/guardrails.py) | Structural JSON schema validation for state & tool args. |
| **Auditability & Observability**| [`harness/logger.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/logger.py) | Structured JSONL logging to `logs/` and UI event streaming. |

---

## 🎨 Glassmorphic Web UI & UX Features

Located in [`web/`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/web/), the user interface features:
* **Interactive Tooltip Popovers:** Hovering over highlighted terms displays definitions and analogies without cluttering the main text with brackets.
* **Non-Overlapping Character Interval Matcher ([`web/app.js`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/web/app.js#L280-L320)):** Single-pass character offset slicing algorithm that guarantees zero HTML tag corruption.
* **Live Harness Step Trace:** Real-time console visualizing `PERCEIVE`, `REASON`, `ACT`, and `REFLECT` events.

---

## 📁 Project Directory Structure

```
AgenticLoop_22PD10/
├── agent/                  # Core ReAct state machine logic (perceive, reason, act, reflect, loop, state)
├── harness/                # Safety harness (engine, retry with jitter, guardrails, fallbacks, logger)
├── memory/                 # Persistent SQLite memory store (memory_store.py)
├── tools/                  # Tool declarations & handlers (registry.py, handlers.py)
├── prompts/                # System prompt templates (reason_system.txt)
├── config/                 # Centralized configuration (default_config.json)
├── docs/                   # Extended design docs, research reports & presentation guides
│   ├── PROJECT_DOCUMENTATION.md      # Master documentation
│   ├── DEVELOPER_APPROACH_SUMMARY.md # Engineering approach summary
│   ├── evaluator_presentation_guide.md# Presentation script & FAQ
│   ├── patterns_research.md          # ReAct research report
│   ├── memory_design.md              # Memory architecture & benchmarks
│   ├── harness_engineering.md        # Harness safety decisions
│   └── demo_walkthrough.md           # Step-by-step demo guide
├── web/                    # Modern glassmorphic Web UI (index.html, style.css, app.js)
├── server.py               # FastAPI backend entry point
└── README.md               # Master README documentation
```

---

## 🚀 Quick Start Guide

### 1. Prerequisites & Setup
```bash
# Clone the repository
git clone https://github.com/PoorvikaGowda23/AgenticLoop_22PD10.git
cd AgenticLoop_22PD10

# Create virtual environment & activate
python -m venv venv
venv\Scripts\activate   # On Windows
source venv/bin/activate # On Linux/macOS

# Install dependencies
pip install -r requirements.txt
```

### 2. Environment Variables
Create a `.env` file in the root directory:
```env
OPENROUTER_API_KEY=your_openrouter_api_key_here
GROQ_API_KEY=your_groq_api_key_here # Optional fallback
```

### 3. Run Application
```bash
python server.py
```
Open your browser and navigate to `http://localhost:8000` to access the interactive web dashboard!

---

## 🎤 Evaluator Quick Reference & FAQ

* **1-Minute Elevator Pitch:** *"Our project is an Autonomous Agentic Loop using the ReAct (Perceive-Reason-Act-Reflect) framework. It features a persistent SQLite memory fast-path that cuts repeated term latency from ~3.2s to under 80ms, protected by an engineering harness with exponential backoff retries and presented via interactive hover tooltips."*
* **Why ReAct over a single prompt?** A single prompt hallucinates or misses terms in dense text. ReAct breaks execution into stateful Perception, Tool Calling, and Reflection iterations.
* **How does memory change behavior?** When terms match SQLite memory, `perceive.py` triggers an instant Fast-Path exit, skipping all LLM reasoning steps and returning results in <80ms.

---

## 📋 Milestone Deliverables Audit

* ✅ **Milestone 1**: Core ReAct loop implementation, tool registry & handlers, system prompts, patterns research report ([`docs/patterns_research.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/patterns_research.md)), working demo.
* ✅ **Milestone 2**: Persistent SQLite memory module ([`memory/memory_store.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/memory/memory_store.py)), fast-path read/write integration, design document ([`docs/memory_design.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/memory_design.md)).
* ✅ **Milestone 3**: Production engineering harness ([`harness/`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/)), retry policy, guardrails, fallbacks, structured logger, central config (`config/default_config.json`), and safety document ([`docs/harness_engineering.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/harness_engineering.md)).
