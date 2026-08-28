import json
import os
import re
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
from agent.state import LoopState
from tools.handlers import SEED_JARGON_DICT
from memory.memory_store import get_memory_store
from config.harness_config import load_config


def _extract_jargon_via_llm(text: str) -> list[str]:
    """Fallback LLM call to extract technical jargon terms from arbitrary domain text.

    Deliberately avoids response_format=json_object because Groq raises BadRequestError
    when the model produces an empty or minimal response under forced JSON mode.
    Instead, requests a plain comma-separated list and parses it locally.
    Uses a model fallback loop for resilience.

    Args:
        text: The technical text to analyze.

    Returns:
        List of identified technical jargon terms/phrases.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return []

    # Read the ordered fallback list from centralized config — single source of truth.
    # No model names are hardcoded here; edit config/default_config.json to change them.
    candidate_models = load_config().model.candidate_models
    # Deduplicate while preserving order (GROQ_MODEL env var may duplicate first entry)
    env_model = os.getenv("GROQ_MODEL", "")
    if env_model and env_model not in candidate_models:
        candidate_models = [env_model] + candidate_models

    system_prompt = (
        "You are a technical jargon extractor. "
        "Read the user's text carefully and identify every specialized or domain-specific technical term "
        "that a non-technical reader would not understand. "
        "Include multi-word technical phrases (e.g. 'log-structured merge-tree', 'consistent hashing', 'sidecar proxy'). "
        "Do NOT include ordinary English words. Do NOT explain the terms. "
        "Output your answer as a JSON object with a single key 'terms' whose value is a JSON array of strings. "
        "Example output format: {\"terms\": [\"Raft consensus\", \"eBPF\", \"token-bucket algorithm\"]}"
    )

    try:
        client = Groq(api_key=api_key)
        for model in candidate_models:
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"Extract all technical jargon from this text:\n\"{text}\""}
                    ],
                    temperature=0.1,
                    max_tokens=512,
                )
                raw = response.choices[0].message.content.strip()
                if not raw:
                    continue

                # Strip any <think>...</think> blocks (some models emit these)
                raw = re.sub(r'<think>.*?</think>', '', raw, flags=re.DOTALL).strip()

                # Try JSON parse first
                try:
                    data = json.loads(raw)
                    terms = data.get("terms", [])
                    result = [str(t).strip() for t in terms if str(t).strip()]
                    if result:
                        print(f"[perceive] LLM extracted {len(result)} jargon terms via {model}")
                        return result
                except (json.JSONDecodeError, AttributeError):
                    pass

                # Fallback: parse a plain comma-separated line or JSON array
                # Try extracting a JSON array from anywhere in the text
                array_match = re.search(r'\[([^\[\]]+)\]', raw)
                if array_match:
                    items = [i.strip().strip('"\'') for i in array_match.group(1).split(',')]
                    result = [i for i in items if i and len(i) > 2]
                    if result:
                        print(f"[perceive] LLM extracted {len(result)} terms (array parse) via {model}")
                        return result

            except Exception as model_err:
                print(f"[perceive] Model {model} failed: {type(model_err).__name__}: {model_err}")
                continue

    except Exception as err:
        print(f"[perceive] LLM jargon extraction error: {err}")

    return []


def perceive(state: LoopState, session_id: str = "") -> LoopState:
    """Perceives the current draft, identifies technical jargon terms, and updates state.

    Runs the full 4-tier extraction pipeline on EVERY iteration so that secondary jargon
    introduced inside definitions is caught and queued in subsequent passes:

      Iteration 0: Scans the original task text in full.
      Iteration N>0: Scans only the *new* parenthetical definition snippets added since
                     the previous iteration (i.e. text inside newly injected brackets),
                     keeping the secondary scan cheap and focused.

    The `_processed_terms` set (stored in state.memory_context) acts as the deduplication
    guard — a term is never re-queued once it has been processed, regardless of how many
    times it appears in the evolving draft.

    Memory Integration (Milestone 2):
      - Calls memory.recall_all(session_id) at the start of every iteration.
      - Stores the full recalled glossary in state.memory_context so reason() can
        reference already-known definitions without making redundant LLM calls.
      - Terms found in memory are still added to remaining_terms (reflect() needs
        them to inline definitions into the draft) but are flagged in
        state.memory_context["_known_terms"] so reason() knows a stored answer exists.

    Args:
        state: The current LoopState object.
        session_id: Logical session identifier used to recall the persistent glossary
                    from SQLite memory. If empty, memory recall is skipped.

    Returns:
        Updated LoopState object.
    """
    # ── Milestone 2: Recall full session glossary from SQLite ──────────────
    if session_id:
        memory = get_memory_store()
        recalled = memory.recall_all(session_id)  # {term: {definition, analogy, iteration_first_seen}}
        private_keys = {k: v for k, v in state.memory_context.items() if k.startswith("_")}
        state.memory_context = {**recalled, **private_keys}
        state.memory_context["_known_terms"] = list(recalled.keys())
    else:
        if not state.memory_context:
            state.memory_context = {}
        state.memory_context.setdefault("_known_terms", [])

    if state.iteration == 0:
        state.current_draft = state.task
        state.memory_context["_processed_terms"] = []
        state.memory_context["_last_draft_snapshot"] = ""

    # Determine which portion of the draft to scan for NEW jargon this iteration:
    #   - Iteration 0: scan the full original text
    #   - Iteration N>0: scan only the parenthetical definition snippets that were
    #     injected since the last iteration (text inside newly added brackets).
    #     This avoids re-scanning the entire growing draft on every pass.
    last_snapshot = state.memory_context.get("_last_draft_snapshot", "")
    if state.iteration == 0 or not last_snapshot:
        scan_text = state.current_draft
    else:
        # Extract only the content inside parentheses added since last snapshot
        new_parentheticals = re.findall(
            r'\(([^()]{10,300})\)',  # match (definition text), skip trivial short brackets
            state.current_draft
        )
        old_parentheticals = re.findall(r'\(([^()]{10,300})\)', last_snapshot)
        old_set = set(old_parentheticals)
        truly_new = [p for p in new_parentheticals if p not in old_set]
        scan_text = " ".join(truly_new) if truly_new else ""
        print(f"[perceive] iter={state.iteration} secondary scan: {len(truly_new)} new definition snippet(s)")

    # Save a snapshot of the draft before this iteration mutates it further
    state.memory_context["_last_draft_snapshot"] = state.current_draft

    processed_set = set(state.memory_context.setdefault("_processed_terms", []))
    draft_text = state.current_draft
    already_queued = {t.lower() for t in state.remaining_terms} | processed_set
    new_terms: list[str] = []

    # 1. Match against SEED_JARGON_DICT keys (case-insensitive)
    for seed_term in SEED_JARGON_DICT.keys():
        pattern = rf'\b{re.escape(seed_term)}\b'
        if re.search(pattern, draft_text, re.IGNORECASE):
            annotated_pattern = rf'\b{re.escape(seed_term)}\b\s*\('
            is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
            key = seed_term.lower()
            if not is_annotated and key not in already_queued:
                new_terms.append(seed_term)

    # 2. Heuristic for technical phrases (e.g., 'request coalescing', 'memory contention')
    tech_phrase_matches = re.findall(
        r'\b(?:request|event|data|cache|network|service|thread|memory|quantum|error|state|liquidity)\s+'
        r'(?:coalescing|clustering|invalidation|contention|starvation|thrashing|pooling|fidelity|correction|noise|pool)\b',
        draft_text,
        re.IGNORECASE
    )
    for phrase in tech_phrase_matches:
        phrase_clean = phrase.strip().lower()
        annotated_pattern = rf'\b{re.escape(phrase_clean)}\b\s*\('
        is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
        if not is_annotated and phrase_clean not in already_queued and phrase_clean not in [t.lower() for t in new_terms]:
            new_terms.append(phrase_clean)

    # 3. Session Memory Scanning — scan the evolving draft for any terms already stored
    # in SQLite memory on ALL iterations, not just iteration 0. This ensures that if a
    # definition injected in iteration N contains a term already known in memory, it is
    # caught and inlined in iteration N+1 without an LLM call.
    if session_id:
        known_in_memory = state.memory_context.get("_known_terms", [])
        for mem_term in known_in_memory:
            mem_lower = mem_term.strip().lower()
            annotated_pattern = rf'\b{re.escape(mem_lower)}\b\s*\('
            is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
            if not is_annotated and mem_lower not in already_queued and mem_lower not in [t.lower() for t in new_terms]:
                if re.search(rf'\b{re.escape(mem_lower)}\b', draft_text, re.IGNORECASE):
                    new_terms.append(mem_term)

    # 4. LLM Secondary-Jargon Extraction — runs on ALL iterations.
    #   - Iteration 0: scans the full original task text.
    #   - Iteration N>0: scans only `scan_text`, which contains only the new parenthetical
    #     definition snippets injected since the last iteration. If no new snippets exist
    #     (scan_text is empty), the LLM call is skipped to avoid wasting tokens.
    # The _processed_terms guard ensures no term is ever re-queued.
    if scan_text.strip():
        extracted = _extract_jargon_via_llm(scan_text)
        for ext_term in extracted:
            ext_clean = ext_term.strip()
            ext_lower = ext_clean.lower()
            annotated_pattern = rf'\b{re.escape(ext_lower)}\b\s*\('
            is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
            if not is_annotated and ext_lower not in already_queued and ext_lower not in [t.lower() for t in new_terms]:
                new_terms.append(ext_clean)

    # Record all newly discovered terms into _processed_terms so they are never re-queued
    for t in new_terms:
        if t.lower() not in state.memory_context["_processed_terms"]:
            state.memory_context["_processed_terms"].append(t.lower())

    # Merge newly discovered terms into remaining_terms
    if new_terms:
        state.remaining_terms = state.remaining_terms + new_terms

    # Classify remaining_terms into memory-known vs. fresh for the perceive log
    known_terms = set(state.memory_context.get("_known_terms", []))
    memory_hits = [t for t in state.remaining_terms if t.lower() in known_terms]
    fresh_terms  = [t for t in state.remaining_terms if t.lower() not in known_terms]

    # ── Instant-path: No remaining terms (all already annotated/simplified) ──
    if len(state.remaining_terms) == 0:
        state.done = True
        state.final_answer = state.current_draft
        state.log_step("perceive", {
            "new_terms_found": [],
            "remaining_terms": [],
            "memory_hits": [],
            "fresh_terms": [],
            "current_draft": state.current_draft,
            "fast_path": "already_fully_simplified",
        })
        return state

    # ── Fast-path: All terms are memory hits → inline directly and finish ──
    # Skips reason/act/reflect LLM calls entirely when nothing new to look up.
    if memory_hits and not fresh_terms:
        import re as _re
        for term in memory_hits:
            entry = state.memory_context.get(term.lower()) or state.memory_context.get(term)
            if not isinstance(entry, dict):
                continue
            definition = entry.get("definition", "").strip()
            if not definition:
                continue
            # Only inline if not already parenthetically annotated
            already_inlined = bool(_re.search(
                rf'\b{_re.escape(term)}\b\s*\(', state.current_draft, _re.IGNORECASE
            ))
            if not already_inlined:
                pattern = _re.compile(rf'\b{_re.escape(term)}\b', _re.IGNORECASE)
                if pattern.search(state.current_draft):
                    state.current_draft = pattern.sub(
                        f"{term} ({definition})", state.current_draft, count=1
                    )
            # Remove from remaining_terms
            state.remaining_terms = [
                t for t in state.remaining_terms if t.lower() != term.lower()
            ]

        state.done = True
        state.final_answer = state.current_draft
        state.log_step("perceive", {
            "new_terms_found": new_terms,
            "remaining_terms": state.remaining_terms,
            "memory_hits": memory_hits,
            "fresh_terms": fresh_terms,
            "current_draft": state.current_draft,
            "fast_path": "all_memory_hits_inlined_directly",
        })
        return state

    state.log_step("perceive", {
        "new_terms_found": new_terms,
        "remaining_terms": state.remaining_terms,
        "memory_hits": memory_hits,
        "fresh_terms": fresh_terms,
        "current_draft": state.current_draft
    })

    return state
