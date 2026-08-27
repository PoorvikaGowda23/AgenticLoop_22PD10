"""Tool Registry and Pydantic Parameter Schemas.

Note:
  jargon_lookup and generate_analogy are LLM-backed tools distinct from reason()'s own LLM call.
  These tools answer "what does X mean" or "give me an analogy for X", whereas reason() answers
  "what cognitive action should the agent perform next."
"""

from typing import Dict, Any, Type
from pydantic import BaseModel, Field
from tools.handlers import jargon_lookup, generate_analogy, readability_score


from typing import Dict, Any, Type, Optional, List


class JargonLookupParams(BaseModel):
    """Parameters for jargon_lookup tool (supports single term or batch list)."""
    term: Optional[str] = Field(default=None, description="A single technical term or acronym to define.")
    terms: Optional[List[str]] = Field(default=None, description="A list of technical terms to define in batch.")


class GenerateAnalogyParams(BaseModel):
    """Parameters for generate_analogy tool."""
    term: str = Field(..., description="The technical term or concept to create an analogy for.")
    context: str = Field(..., description="The surrounding context sentence or paragraph.")


class ReadabilityScoreParams(BaseModel):
    """Parameters for readability_score tool."""
    text: str = Field(..., description="The text passage to evaluate for readability grade level.")


# Registry mapping tool names to their Pydantic parameter schema classes
TOOL_SCHEMAS: Dict[str, Type[BaseModel]] = {
    "jargon_lookup": JargonLookupParams,
    "generate_analogy": GenerateAnalogyParams,
    "readability_score": ReadabilityScoreParams,
}

# Central TOOLS dictionary containing params_model and handler for each tool
TOOLS: Dict[str, Dict[str, Any]] = {
    "jargon_lookup": {
        "params_model": JargonLookupParams,
        "handler": jargon_lookup,
    },
    "generate_analogy": {
        "params_model": GenerateAnalogyParams,
        "handler": generate_analogy,
    },
    "readability_score": {
        "params_model": ReadabilityScoreParams,
        "handler": readability_score,
    },
}


def get_tool_schema(tool_name: str) -> Dict[str, Any]:
    """Retrieve the JSON schema for a registered tool's parameter model.

    Args:
        tool_name: The string identifier of the tool.

    Returns:
        JSON Schema dictionary generated from the tool's Pydantic model.

    Raises:
        ValueError: If tool_name is not registered in TOOL_SCHEMAS.
    """
    if tool_name not in TOOL_SCHEMAS:
        raise ValueError(f"Unknown tool name '{tool_name}'. Available tools: {list(TOOL_SCHEMAS.keys())}")
    return TOOL_SCHEMAS[tool_name].model_json_schema()
