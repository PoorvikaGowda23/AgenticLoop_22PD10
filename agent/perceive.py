"""Step 1: Perceive — Structures input task and identifies jargon terms."""

import json
import os
import re
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
from agent.state import LoopState
from tools.handlers import SEED_JARGON_DICT
from memory.memory_store import get_memory_store


def _extract_jargon_via_llm(text: str) -> list[str]:
    """Fallback LLM call to extract technical jargon terms from arbitrary domain text.

    Args:
        text: The technical text to analyze.

    Returns:
        List of identified technical jargon terms/phrases.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return []

    try:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "qwen/qwen3.6-27b"),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a technical jargon extractor. Identify all specialized, complex, "
                        "or technical terms and phrases in the input text that a non-technical reader "
                        "would struggle to understand. Return ONLY valid JSON in format: {\"terms\": [\"term1\", \"term2\", ...]}"
                    )
                },
                {"role": "user", "content": f"Text to extract jargon from:\n\"{text}\""}
            ],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        data = json.loads(response.choices[0].message.content)
        terms = data.get("terms", [])
        return [str(t).strip() for t in terms if str(t).strip()]
    except Exception as err:
        print(f"[perceive] LLM jargon extraction warning: {err}")
        return []


def perceive(state: LoopState, session_id: str = "") -> LoopState:
    """Perceives the current draft, identifies technical jargon terms, and updates state.

    Scans `state.current_draft` on EVERY iteration (not only iteration 0) so that
    new complex terms introduced inside definitions are also caught and queued.

    Memory Integration (Milestone 2):
      - Calls memory.recall_all(session_id) at the start of every iteration.
      - Stores the full recalled glossary in state.memory_context so reason() can
        reference already-known definitions without making redundant LLM calls.
      - Terms found in memory are still added to remaining_terms (reflect() needs
        them to inline definitions into the draft) but are flagged in
        state.memory_context["_known_terms"] so reason() knows a stored answer exists.

    On iteration 0:
      - Sets state.current_draft = state.task before scanning.
      - If local seed dictionary & heuristics find no terms, uses LLM jargon extraction
        to guarantee terms are detected for ANY technical domain (quantum, genomics, finance).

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

    # 3. Session Memory Scanning — scan draft_text for any terms already stored in SQLite memory.
    # If memory already contains terms for this passage, we can skip the expensive LLM call entirely!
    if session_id and state.iteration == 0:
        known_in_memory = state.memory_context.get("_known_terms", [])
        for mem_term in known_in_memory:
            mem_lower = mem_term.strip().lower()
            annotated_pattern = rf'\b{re.escape(mem_lower)}\b\s*\('
            is_annotated = bool(re.search(annotated_pattern, draft_text, re.IGNORECASE))
            if not is_annotated and mem_lower not in already_queued and mem_lower not in [t.lower() for t in new_terms]:
                if re.search(rf'\b{re.escape(mem_lower)}\b', draft_text, re.IGNORECASE):
                    new_terms.append(mem_term)

    # 4. LLM Fallback Extraction (ONLY call LLM if seed + heuristics + memory yielded fewer than 3 terms)
    if state.iteration == 0 and len(new_terms) < 3:
        extracted = _extract_jargon_via_llm(draft_text)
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
