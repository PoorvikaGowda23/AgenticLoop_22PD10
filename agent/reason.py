"""Step 2: Reason — ReAct decision step using Groq API."""

import json
import os
from pathlib import Path
from typing import Literal, Optional, Dict, Any
from groq import Groq
from pydantic import BaseModel, Field, ValidationError

from agent.state import LoopState
from tools.registry import get_tool_schema, TOOL_SCHEMAS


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


def reason(state: LoopState, model: str = "llama-3.3-70b-versatile") -> Dict[str, Any]:
    """Consults the Groq LLM to make a ReAct decision on what action to take next.

    Args:
        state: The current LoopState object.
        model: Model name for reasoning (default: llama-3.3-70b-versatile).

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

    user_content = (
        f"--- CURRENT STATE ---\n"
        f"Task Passage: \"{state.task}\"\n"
        f"Current Draft: \"{state.current_draft}\"\n"
        f"Remaining Jargon Terms: {state.remaining_terms}\n"
        f"Target Readability: <= {state.target_readability}\n"
        f"Current Readability: {state.current_readability}\n"
        f"Reflection Summary: \"{state.reflection_summary}\"\n"
        f"Tool Schemas: {json.dumps(schemas_summary)}\n\n"
        "Instructions: Reason in ReAct format. Output ONLY valid JSON matching AgentDecision schema."
    )

    selected_model = os.getenv("GROQ_MODEL", model)
    candidate_models = [selected_model, "qwen/qwen3.6-27b", "openai/gpt-oss-120b", "llama3-70b-8192"]
    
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
