# 🤖 AgenticLoop — Autonomous Technical Jargon Simplifier

An agentic AI system built on the **ReAct (Perceive → Reason → Act → Reflect)** framework that automatically extracts, defines, and simplifies complex technical jargon for non-technical readers.

Featuring a **fast-path SQLite memory store**, an **engineering harness** with retry/guardrail protections, and a sleek **interactive glassmorphism web UI with popover tooltips**.

---

## 🏗️ Overall Architecture

The system operates as an autonomous multi-stage state machine backed by a resilient harness and persistent memory:

```
                  ┌──────────────────────────────────────────────┐
                  │                 User Input                   │
                  └──────────────────────┬───────────────────────┘
                                         │
                                         ▼
                               ┌───────────────────┐
                               │   Harness Engine  │
                               └─────────┬─────────┘
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │           1. PERCEIVE STEP            │
                     │  - Extract candidate jargon terms     │
                     │  - Query SQLite Memory Store          │
                     └───────────────────┬───────────────────┘
                                         │
                   ┌─────────────────────┴─────────────────────┐
                   │ Memory Hit (All terms in cache)?          │
                   └──────────┬──────────────────────┬─────────┘
                           YES│                      │NO
                              ▼                      ▼
                    ┌──────────────────┐   ┌──────────────────┐
                    │ Fast-Path Exit   │   │  2. REASON STEP  │
                    │ Inline Memory    │   │  - LLM Decision  │
                    │ Set state.done   │   │  - Select Tools  │
                    └──────────────────┘   └─────────┬────────┘
                                                     │
                                                     ▼
                                           ┌──────────────────┐
                                           │   3. ACT STEP    │
                                           │  - Run Tools     │
                                           │  - Save to Memory│
                                           └─────────┬────────┘
                                                     │
                                                     ▼
                                           ┌──────────────────┐
                                           │ 4. REFLECT STEP  │
                                           │  - Verify Output │
                                           │  - Check Stop    │
                                           └─────────┬────────┘
                                                     │
                                                     ▼
                                           ┌──────────────────┐
                                           │ Loop / Complete  │
                                           └──────────────────┘
```

### Component Breakdown

1. **Perceive Step (`agent/perceive.py`)**: Parses incoming text, identifies technical terms using NLP heuristics, and performs a pre-flight memory check in SQLite. If all terms exist in cache, it executes a fast-path instant exit.
2. **Reason Step (`agent/reason.py`)**: Prompts the LLM to analyze missing terms, decide required tools, and format tool calls.
3. **Act Step (`agent/act.py`)**: Executes tool functions (`define_term`, `add_analogy`), updates execution state, and persists newly resolved definitions to SQLite.
4. **Reflect Step (`agent/reflect.py`)**: Evaluates answer quality, verifies term resolution, and determines whether another loop iteration is needed or if work is complete.
5. **Engineering Harness (`harness/`)**: Wraps the loop with exponential backoff retries, JSON schema guardrails, iteration limit fallbacks, and structured JSONL logging.
6. **Web UI (`web/` + `server.py`)**: A modern interface featuring non-overlapping character interval highlighting and glassmorphic hover popover tooltips.

---

## 🌟 Key Features

* 🚀 **Fast-Path Memory Cache**: Reads directly from SQLite (`memory.db`) before calling the LLM, reducing latency for repeated terms from ~3s to <100ms.
* 💡 **Interactive Tooltip Popovers**: Displays simplified definitions and analogies on term hover without altering or cluttering original text output.
* 🛡️ **Robust Engineering Harness**: Protects against infinite loops, LLM rate limits, malformed tool calls, and unexpected tool exceptions.
* 📊 **Structured Real-Time Logging**: Emits JSON-formatted execution traces for auditability and real-time visualization in the web console.

---

## 📁 Project Structure

```
AgenticLoop_22PD10/
├── agent/                  # Core ReAct Agent Engine
│   ├── perceive.py         # Perception & fast-path memory lookup
│   ├── reason.py           # LLM reasoning & tool invocation planning
│   ├── act.py              # Tool dispatch & execution handling
│   ├── reflect.py          # Self-reflection & stopping criteria
│   ├── state.py            # Agent execution state model
│   └── loop.py             # ReAct loop orchestrator
├── harness/                # Production Harness & Guardrails
│   ├── engine.py           # Wrapped loop execution harness
│   ├── guardrails.py       # Input/Output schema validation
│   ├── retry.py            # Exponential backoff retry handler
│   ├── fallbacks.py        # Graceful degradation on max-iteration hits
│   └── logger.py           # Structured JSON logging
├── memory/                 # Persistent Memory Layer
│   └── memory_store.py     # SQLite key-value store for jargon definitions
├── tools/                  # Tool Definitions & Handlers
│   ├── registry.py         # Tool JSON schema declarations
│   └── handlers.py         # Implementation of tool execution & DB persistence
├── prompts/                # System Prompt Templates
│   └── reason_system.txt   # Prompt template for ReAct reasoning
├── config/                 # System Configurations
│   └── default_config.json # Thresholds, paths, and iteration settings
├── docs/                   # Documentation & Research Reports
│   ├── patterns_research.md# Agentic design patterns research
│   ├── memory_design.md    # Memory architecture & fast-path benchmarks
│   ├── harness_engineering.md # Harness safety decisions & failure modes
│   └── demo_walkthrough.md # End-to-end demo execution guide
├── web/                    # Modern Glassmorphic Web Interface
│   ├── index.html          # Clean interactive app UI
│   ├── style.css           # Custom CSS with popover tooltips & styling
│   └── app.js              # Character-offset interval highlighter logic
├── server.py               # FastAPI backend entry point
└── README.md               # Project documentation
```

---

## 🚀 Quick Start

### 1. Prerequisites
* Python 3.10+
* OpenRouter API Key (or OpenAI/compatible LLM key) set in `.env`

### 2. Setup Environment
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

### 3. Environment Variables
Create a `.env` file in the root directory:
```env
OPENROUTER_API_KEY=your_openrouter_api_key_here
```

### 4. Run Application
```bash
python server.py
```
Open your browser and navigate to `http://localhost:8000` to start using the Interactive Jargon Simplifier!

---

## 📑 Milestone Deliverables Summary

* **Milestone 1**: Core ReAct loop implementation (`perceive`, `reason`, `act`, `reflect`), tool registry & handlers, system prompts, patterns research report ([`docs/patterns_research.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/patterns_research.md)), working demo.
* **Milestone 2**: Persistent SQLite memory module ([`memory/memory_store.py`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/memory/memory_store.py)), fast-path read/write integration, design document ([`docs/memory_design.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/memory_design.md)).
* **Milestone 3**: Production engineering harness ([`harness/`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/harness/)), retry policy, guardrails, fallbacks, structured logger, central config (`config/default_config.json`), and safety document ([`docs/harness_engineering.md`](file:///c:/Users/user/Desktop/AgenticLoop_22PD10/docs/harness_engineering.md)).
