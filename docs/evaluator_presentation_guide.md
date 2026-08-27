# 🎤 Evaluator Presentation Guide: Agentic Jargon Simplifier

This guide provides a structured script, architectural walkthrough, key technical highlights, and anticipated Q&A to help you present your project to an evaluator or interviewer.

---

## 1. ⏱️ The 1-Minute Elevator Pitch

> *"Our project is an **Autonomous Agentic Loop** designed to simplify complex technical jargon for non-technical readers.*
> 
> *Instead of relying on a single monolithic LLM prompt, we built a **ReAct (Perceive → Reason → Act → Reflect) architecture** wrapped inside a **production engineering harness**. It features a **persistent SQLite fast-path memory cache** that cuts latency for repeated terms from ~3 seconds to under 80ms, and presents simplified definitions to users via interactive hover tooltips in a glassmorphic Web UI."*

---

## 2. 🏛️ The 4 Core Architectural Pillars

When explaining your codebase, group your work into these **4 clear layers**:

```
 ┌─────────────────────────────────────────────────────────────┐
 │ 1. USER INTERFACE (Web UI - FastAPI + JS Interval Matcher) │
 └──────────────────────────────┬──────────────────────────────┘
                                │
 ┌──────────────────────────────▼──────────────────────────────┐
 │ 2. ENGINEERING HARNESS (Guardrails, Retry with Jitter, Logs)│
 └──────────────────────────────┬──────────────────────────────┘
                                │
 ┌──────────────────────────────▼──────────────────────────────┐
 │ 3. REACT AGENT LOOP (Perceive ➔ Reason ➔ Act ➔ Reflect)     │
 └──────────────────────────────┬──────────────────────────────┘
                                │
 ┌──────────────────────────────▼──────────────────────────────┐
 │ 4. PERSISTENT MEMORY LAYER (SQLite Fast-Path Glossary)      │
 └─────────────────────────────────────────────────────────────┘
```

---

## 3. 🔄 Step-by-Step Flow (What Happens When User Enters Text)

Walk the evaluator through a single request from start to finish:

### **Step 1: PERCEIVE (`agent/perceive.py`)**
1. **Term Discovery:** The agent scans incoming text for complex jargon using a 4-tier pipeline:
   - *Tier 1:* Pre-built seed dictionary (`throughput`, `latency`, `API`).
   - *Tier 2:* Compound phrase regex (`memory contention`, `thread starvation`).
   - *Tier 3:* SQLite memory lookup (terms seen in previous sessions).
   - *Tier 4:* LLM fallback extractor (for novel domains like Quantum or Genomics).
2. **Fast-Path Check (⚡ Key Highlight):** 
   - If *all* discovered terms already exist in the SQLite memory store, `perceive.py` immediately inlines their definitions and sets `state.done = True`.
   - **Result:** Entire LLM reasoning loop is bypassed, reducing response time from ~3s to <80ms!

### **Step 2: REASON (`agent/reason.py`)**
- If there are new/unknown terms, the agent queries the LLM using a structured ReAct prompt (`prompts/reason_system.txt`).
- The LLM outputs a thought trace and selects tool calls (e.g., `define_term`, `add_analogy`).

### **Step 3: ACT (`agent/act.py` & `tools/handlers.py`)**
- Dispatches and executes the selected tool function.
- **Memory Write-Back:** Automatically saves newly resolved definitions and analogies into the persistent SQLite database (`memory.db`).

### **Step 4: REFLECT (`agent/reflect.py`)**
- Evaluates whether all terms in the passage have been simplified.
- If unannotated terms remain, it queues another loop iteration.
- If all terms are resolved, it sets `state.done = True` and returns the final result.

---

## 4. 🛡️ Harness & Resiliency (Milestone 3 Highlights)

Be sure to explain how you made the agent **production-ready**:

1. **Exponential Backoff with Jitter (`harness/retry.py`):** Handles API rate limits (HTTP 429) by waiting exponentially longer ($1\text{s} \rightarrow 2\text{s} \rightarrow 4\text{s} \rightarrow 8\text{s}$) with random time variation to avoid API bans.
2. **Iteration Safety Cap (`harness/fallbacks.py`):** Prevents infinite execution loops by capping max iterations (default: 5). If hit, it gracefully falls back to returning the best available draft.
3. **Structured JSON Logging (`harness/logger.py`):** Records every ReAct step into `.jsonl` log files for auditability and live UI console streaming.

---

## 5. 🎨 UI & UX Innovations

Explain why your UI stands out:

* **Interactive Tooltip Popovers:** Instead of stuffing bulky definitions directly inside brackets (which makes text unreadable), terms are highlighted in clean emerald green. Hovering pops up a glassmorphic card with definition and analogy.
* **Non-Overlapping Interval Matcher:** Custom JavaScript algorithm (`web/app.js`) matches character offsets instead of global regex string replace, preventing corruption of HTML attributes or nested tags.

---

## 🙋 Likely Evaluator Questions & Your Answers

### **Q1: Why use a ReAct loop instead of a single LLM prompt?**
> *"A single prompt often hallucinates, misses terms in dense passages, or fails on long texts. The ReAct state machine breaks the task into explicit Perception, Tool Calling, and Verification steps, allowing self-reflection and iterative correction."*

### **Q2: How do you prevent infinite loops if the LLM gets stuck?**
> *"Our engineering harness (`harness/engine.py`) enforces a hard iteration limit (configured in `default_config.json`). Additionally, `perceive.py` tracks a `_processed_terms` set so terms are never queued twice."*

### **Q3: How does persistent memory improve performance?**
> *"We use SQLite (`memory/memory_store.py`). When a user submits text with previously simplified terms, the system detects a 'Memory Hit' during Perception. It inlines the definition instantly without calling the LLM, reducing latency by over 95%."*

### **Q4: How do you handle API rate limits?**
> *"Our retry engine (`harness/retry.py`) uses exponential backoff with randomized jitter to handle rate limits gracefully without crashing the server."*

---

## 📋 Recommended Demo Checklist for Evaluator

1. **First Run (Fresh Term):** Enter a technical passage (e.g., *"The microservices architecture suffers from severe memory contention and thread starvation"*). Show the ReAct loop iterating in the UI console log.
2. **Hover Tooltips:** Hover over the highlighted terms (`throughput`, `memory contention`) in the output panel to demonstrate the sleek popover tooltips.
3. **Second Run (Memory Hit Fast-Path):** Re-submit the exact same passage. Show the evaluator how it completes **instantly (<100ms)** via SQLite memory fast-path bypass!
