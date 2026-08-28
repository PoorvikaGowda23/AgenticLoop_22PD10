"""Step 2: Reason — ReAct decision step using Groq API."""

import json
import os
from pathlib import Path
from typing import Literal, Optional, Dict, Any
from groq import Groq
from pydantic import BaseModel, Field, ValidationError

from agent.state import LoopState
from tools.registry import get_tool_schema, TOOL_SCHEMAS
from config.harness_config import load_config


class MalformedResponseError(Exception):
    """Raised when the LLM output cannot be parsed or validated against AgentDecision schema."""
    pass


class AgentDecision(BaseModel):
    """Pydantic model representing the output decision of the reason() step."""
    thought: str = Field(..., description="ReAct thought reasoning trace.")
    action: Optional[Literal["jargon_lookup", "generate_analogy", "readability_score"]] = Field(
        default=None, description="Tool action to execute, or None if providing final_answer."
    )
    action_input: Optional[Dict[str, Any]] = Field(
        default=None, description="Parameters dictionary passed to the selected tool action."
    )
    final_answer: Optional[str] = Field(
        default=None, description="Final simplified passage when simplification is complete."
    )


def _load_system_prompt() -> str:
    """Load system prompt from prompts/reason_system.txt."""
    prompt_path = Path(__file__).parent.parent / "prompts" / "reason_system.txt"
    if prompt_path.exists():
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    return "You are a ReAct reasoning agent simplifying technical jargon."


def reason(state: LoopState, model: str = "") -> Dict[str, Any]:
    """Consults the Groq LLM to make a ReAct decision on what action to take next.

    Args:
        state: The current LoopState object.
        model: Primary model name for reasoning. Defaults to the 'name' field in
               config/default_config.json (no hardcoded model strings here).

    Returns:
        Validated decision dictionary (decision.model_dump()).

    Raises:
        MalformedResponseError: If the LLM output cannot be parsed or fails Pydantic validation.
    """
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY environment variable is not set.")
    
    client = Groq(api_key=api_key)

    system_prompt = _load_system_prompt()

    # Build schema descriptions for prompt
    schemas_summary = {}
    for tool_name in TOOL_SCHEMAS.keys():
        schemas_summary[tool_name] = get_tool_schema(tool_name)

    # ── Build "Already known" block ────────────────────────────────────────
    # Each memory-known term is rendered as one explicit line so the LLM can
    # match RULE 1 in the system prompt without any JSON parsing.
    # Format:  Already known: <term>: <definition>  [analogy: <analogy>]
    known_terms_list = state.memory_context.get("_known_terms", [])
    already_known_lines: list[str] = []
    for t in known_terms_list:
        entry = state.memory_context.get(t)
        if not isinstance(entry, dict):
            continue
        defn   = entry.get("definition", "").strip()
        analogy = entry.get("analogy", "").strip()
        if not defn:
            continue                          # skip entries with no definition yet
        line = f"  Already known: {t}: {defn}"
        if analogy:
            line += f"  [analogy: {analogy}]"
        already_known_lines.append(line)

    already_known_block = (
        "\n".join(already_known_lines)
        if already_known_lines
        else "  (none — all terms are fresh)"
    )

    # ── Separate remaining_terms into known vs fresh for the LLM ───────────
    known_set   = set(known_terms_list)
    fresh_terms = [t for t in state.remaining_terms if t.lower() not in known_set]
    memory_terms = [t for t in state.remaining_terms if t.lower() in known_set]

    user_content = (
        f"--- CURRENT STATE ---\n"
        f"Task Passage: \"{state.task}\"\n"
        f"Current Draft: \"{state.current_draft}\"\n"
        f"Remaining Jargon Terms (all): {state.remaining_terms}\n"
        f"  → Fresh terms (need jargon_lookup): {fresh_terms}\n"
        f"  → Memory terms (reuse stored value, NO tool call): {memory_terms}\n"
        f"\n--- ALREADY KNOWN (from memory — reuse these directly, do NOT call jargon_lookup) ---\n"
        f"{already_known_block}\n"
        f"\n--- METRICS ---\n"
        f"Target Readability: <= {state.target_readability}\n"
        f"Current Readability: {state.current_readability}\n"
        f"Reflection Summary: \"{state.reflection_summary}\"\n"
        f"Tool Schemas: {json.dumps(schemas_summary)}\n\n"
        "Instructions: Reason in ReAct format. Output ONLY valid JSON matching the output schema."
    )

    # Resolve the primary model: env var > explicit arg > config default
    cfg = load_config()
    default_model = cfg.model.name
    selected_model = os.getenv("GROQ_MODEL") or model or default_model
    # Build ordered fallback list from centralized config — single source of truth.
    # The `selected_model` is placed first so it is tried before the remaining candidates.
    cfg_candidates = cfg.model.candidate_models
    candidate_models = [selected_model] + [m for m in cfg_candidates if m != selected_model]
    
    response = None
    last_err = None

    for m in candidate_models:
        try:
            response = client.chat.completions.create(
                model=m,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.2,
                response_format={"type": "json_object"}
            )
            if response:
                break
        except Exception as err:
            last_err = err

    if not response:
        raise MalformedResponseError(f"API call failed across candidate models: {str(last_err)}")

    raw_text = response.choices[0].message.content.strip()



    try:
        parsed_json = json.loads(raw_text)
        decision = AgentDecision.model_validate(parsed_json)
    except (json.JSONDecodeError, ValidationError) as err:
        raise MalformedResponseError(f"Failed to parse/validate LLM response: {str(err)}. Raw text: '{raw_text}'") from err

    decision_dict = decision.model_dump()
    state.last_action = decision_dict
    state.log_step("reason", decision_dict)

    return decision_dict
