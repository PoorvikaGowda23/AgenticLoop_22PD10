# Agentic Reasoning Patterns Research & Selection

This document provides a research evaluation of core agentic reasoning patterns—**ReAct**, **Reflexion**, **Chain-of-Thought (CoT)**, **Tree of Thoughts (ToT)**, and **Language Agent Tree Search (LATS)**—along with the architectural justification for applying **ReAct** in the **Technical Jargon Simplifier** agent loop.

---

## 1. Explanation of Agentic Reasoning Patterns

### 1.1 ReAct (Reasoning + Acting)
- **How it Works**: ReAct interleaves reasoning trace generation ("Thoughts") with domain-specific tool executions ("Actions") and environment observations ("Observations"). The model operates in an explicit loop: `Thought -> Action -> Observation -> Thought`.
- **Strengths**: Enables dynamic info-gathering, grounds model decisions in real tool outputs, and prevents hallucination.
- **Limitations**: Can get stuck in loops if tool responses are noisy or uninformative.

### 1.2 Reflexion (Self-Evaluation & Verbal Reinforcement)
- **How it Works**: Reflexion extends ReAct by incorporating an explicit evaluation and reflection step after action execution. The agent evaluates its past performance against target metrics, produces a verbal critique summary, and feeds this feedback into future iterations.
- **Strengths**: Enables self-correction and iterative quality improvement without fine-tuning.
- **Limitations**: Relies heavily on accurate evaluation heuristics.

### 1.3 Chain-of-Thought (CoT)
- **How it Works**: Encourages the language model to break down complex multi-step reasoning problems into intermediate linear steps (`Step 1 -> Step 2 -> Step 3 -> Final Answer`) before producing a response.
- **Strengths**: Simple to implement via prompting; significantly improves mathematical and formal logic performance.
- **Limitations**: Linear and unidirectional; lacks support for backtracking or external tool integration.

### 1.4 Tree of Thoughts (ToT)
- **How it Works**: Generalizes CoT by exploring multiple reasoning branches concurrently as a tree structure. It generates multiple candidate thoughts at each node, evaluates them via heuristic search algorithms (BFS/DFS), and backtracks when branches prove unpromising.
- **Strengths**: Solves complex combinatorial exploration problems requiring lookahead search.
- **Limitations**: High LLM token cost and latency due to multiple branch evaluations per step.

### 1.5 Language Agent Tree Search (LATS)
- **How it Works**: Combines tree-based search (ToT), Monte Carlo Tree Search (MCTS), external tool execution (ReAct), and self-reflection (Reflexion). Nodes represent state-action pairs, and MCTS selection/expansion/simulation policies optimize long-horizon search.
- **Strengths**: State-of-the-art accuracy for highly complex multi-step planning and coding benchmarks.
- **Limitations**: Extremely expensive, computationally slow, and heavy setup overhead.

---

## 2. Pattern Applied & Use Case Rationale

### Applied Pattern: ReAct (Reasoning + Acting) + Reflexion

In our implementation, we applied **ReAct** (augmented with **Reflexion** evaluation in `reflect.py`):

1. **ReAct Decision Loop (`agent/reason.py` & `agent/act.py`)**:
   - `reason()` generates a `thought` and selects an `action` (`jargon_lookup`, `generate_analogy`, `readability_score`) with structured `action_input` parameters.
   - `act()` executes the selected tool mechanically and feeds the output observation to `reflect()`.

2. **Reflexion Evaluation (`agent/reflect.py`)**:
   - Evaluates whether `remaining_terms` is empty and `current_readability <= target_readability`.
   - Generates a `reflection_summary` describing remaining unsimplified terms and readability gaps, which is fed back into `perceive()` and `reason()` on the next iteration.

### Why This Choice Fits the Use Case:
- **Technical Text Simplification** is an iterative refinement task. The agent needs to query plain-English definitions for specific obscure terms (`jargon_lookup`), generate analogies for complex concepts (`generate_analogy`), and measure formal grade level (`readability_score`).
- ReAct provides the precise control flow needed to decide *which* term to simplify next, while Reflexion ensures the loop continues refining until both jargon coverage and readability goals are satisfied.
