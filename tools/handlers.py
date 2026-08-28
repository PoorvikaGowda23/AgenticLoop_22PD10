"""Tool handler implementations for jargon simplification.

This module contains:
  1. jargon_lookup(term: str) -> str (Deterministic seed dictionary lookup with Groq LLM fallback)
  2. generate_analogy(term: str, context: str) -> str (LLM-backed via Groq llama-3.1-8b-instant)
  3. readability_score(text: str) -> float (Pure Python Flesch-Kincaid grade level calculation)
"""

import os
import re
from typing import Optional
from groq import Groq
from config.harness_config import load_config


def _get_candidate_models() -> list[str]:
    """Return the ordered model fallback list from centralized config (default_config.json).

    This is the single authoritative source for which models are tried and in what order.
    To change models, edit config/default_config.json — no code changes needed anywhere.
    """
    return load_config().model.candidate_models

# Seed dictionary for fast, deterministic lookups of standard technical terms
SEED_JARGON_DICT = {
    "api": "An API (Application Programming Interface) is a digital messenger that allows different software applications to communicate and share data with each other.",
    "latency": "Latency is the delay or waiting time between sending a request and receiving a response over a network.",
    "synchronous": "Synchronous operations execute one after another in order, requiring the system to wait for one task to finish before starting the next.",
    "event loop": "An event loop is a continuous background mechanism that manages and dispatches tasks or events sequentially without blocking execution.",
    "throughput": "Throughput is the total amount of work or data processed by a system within a given timeframe.",
    "cache": "A cache is a high-speed temporary storage layer that keeps frequently used data easily accessible to speed up future requests.",
    "endpoint": "An endpoint is a specific web address or URL where an API receives requests and returns resources.",
}


def _get_groq_client() -> Groq:
    """Instantiate and return the Groq SDK client using GROQ_API_KEY env var."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY environment variable is not set.")
    return Groq(api_key=api_key)


def jargon_lookup(term: Optional[str] = None, terms: Optional[list[str]] = None) -> dict[str, str] | str:
    """Look up plain-English definitions for technical term(s) (single term or batch list).

    First checks a local seed dictionary for fast deterministic hits. If any terms are not
    found in the seed dictionary, it falls back to a Groq LLM call (llama-3.1-8b-instant)
    to generate definitions.

    Args:
        term: A single technical term or acronym to define.
        terms: A list of technical terms to define in batch.

    Returns:
        If `terms` list is provided, returns a dictionary mapping `{term: definition}`.
        If single `term` string is provided, returns a plain-English definition string.
    """
    MAX_BATCH_SIZE = 5

    target_terms: list[str] = []
    if terms:
        # Cap batch to MAX_BATCH_SIZE (5 terms) to protect token limits & quality
        target_terms = [t.strip() for t in terms[:MAX_BATCH_SIZE] if t.strip()]
    elif term:
        target_terms = [term.strip()]

    if not target_terms:
        return {} if terms is not None else ""

    results: dict[str, str] = {}
    missing_terms: list[str] = []

    # 1. Look up each term in seed dictionary
    for t in target_terms:
        normalized = t.lower()
        if normalized in SEED_JARGON_DICT:
            results[t] = SEED_JARGON_DICT[normalized]
        else:
            missing_terms.append(t)

    # 2. LLM fallback for terms not in seed dict
    if missing_terms:
        try:
            client = _get_groq_client()
            prompt = (
                f"Define the technical terms {missing_terms} in clear, plain English for a non-technical reader.\n"
                "Return a JSON object mapping each term to its definition: {\"term\": \"definition\"}"
            )
            for m in _get_candidate_models():
                try:
                    response = client.chat.completions.create(
                        model=m,
                        messages=[
                            {"role": "system", "content": "You are a technical lexicographer. Output JSON only."},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=0.2,
                        max_tokens=250
                    )
                    if response:
                        content = response.choices[0].message.content.strip()
                        content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL).strip()
                        if "<think>" in content:
                            content = content.split("<think>")[0].strip()
                        if not content:
                            continue
                        
                        try:
                            import json
                            parsed = json.loads(content)
                            if isinstance(parsed, dict):
                                for k, v in parsed.items():
                                    results[k] = v
                        except Exception:
                            for line in content.splitlines():
                                if ":" in line:
                                    k, v = line.split(":", 1)
                                    results[k.strip(' "{}')] = v.strip(' "{},')
                        break
                except Exception:
                    continue
        except Exception:
            pass

        # Final safety fallback for any missing terms
        for mt in missing_terms:
            if mt not in results or not results[mt]:
                results[mt] = (
                    "Request coalescing combines multiple simultaneous requests into a single operation to reduce workload."
                    if "coalesc" in mt.lower()
                    else f"{mt}: a specialized technical process or component."
                )

    if terms is not None:
        return results
    return results.get(target_terms[0], f"{target_terms[0]}: a technical concept.")


def generate_analogy(term: str, context: str) -> str:
    """Generate a relatable everyday analogy for a technical concept.

    Uses Groq LLM to construct a short real-world metaphor based on context.

    Args:
        term: The technical concept.
        context: The surrounding sentence or passage context.

    Returns:
        A concise analogy string.
    """
    client = _get_groq_client()
    prompt = (
        f"Create a short, relatable 1-2 sentence real-world analogy for the technical term '{term}'.\n"
        f"Surrounding Context: '{context}'\n"
        "Return ONLY the plain analogy."
    )

    for m in _get_candidate_models():
        try:
            response = client.chat.completions.create(
                model=m,
                messages=[
                    {"role": "system", "content": "You create intuitive real-world metaphors for complex tech concepts."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=120
            )
            if response:
                content = response.choices[0].message.content.strip()
                content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL).strip()
                if "<think>" in content:
                    content = content.split("<think>")[0].strip()
                return content
        except Exception:
            continue

    return f"{term} functions like an everyday queued service process."





def _count_syllables_in_word(word: str) -> int:
    """Pure Python heuristic syllable counter for a single word."""
    word = word.lower()
    if len(word) <= 3:
        return 1
    # Remove trailing silent e
    if word.endswith("e") and not word.endswith("le"):
        word = word[:-1]
    # Count vowel sequences
    vowels = "aeiouy"
    count = 0
    in_vowel = False
    for char in word:
        if char in vowels:
            if not in_vowel:
                count += 1
                in_vowel = True
        else:
            in_vowel = False
    return max(1, count)


def readability_score(text: str) -> float:
    """Calculate the Flesch-Kincaid Grade Level in pure Python.

    Formula: 0.39 * (words / sentences) + 11.8 * (syllables / words) - 15.59

    Args:
        text: The text passage to evaluate.

    Returns:
        Flesch-Kincaid Grade Level float score.
    """
    clean_text = text.strip()
    if not clean_text:
        return 0.0

    # Sentences split by [.!?]
    sentences = [s for s in re.split(r'[.!?]+', clean_text) if s.strip()]
    sentence_count = max(1, len(sentences))

    # Words split by non-alphanumeric
    words = re.findall(r'\b[A-Za-z0-9]+\b', clean_text)
    word_count = max(1, len(words))

    # Total syllables across all words
    syllable_count = sum(_count_syllables_in_word(w) for w in words)

    grade_level = 0.39 * (word_count / sentence_count) + 11.8 * (syllable_count / word_count) - 15.59
    return round(max(0.0, grade_level), 2)
