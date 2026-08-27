"""Step 3: Act — Executes tool decisions made by the reason step.

Note:
  This function strictly executes pre-determined decisions passed in from reason().
  It has NO branching or decision-making logic of its own regarding WHAT action to take;
  it only validates parameters, invokes the registered tool handler, and returns the result payload.
"""

from typing import Dict, Any
import pydantic
from agent.state import LoopState
from tools.registry import TOOLS


def act(decision: Dict[str, Any], state: LoopState) -> Dict[str, Any]:
    """Executes the tool action specified by the decision dictionary.

    Args:
        decision: The decision dictionary output by reason(), containing 'action' and 'action_input'.
        state: The current LoopState object.

    Returns:
        Execution result dictionary containing 'tool', 'input', 'output', and 'error' (or {'skipped': True}).
    """
    action_name = decision.get("action")

    # 1. If no action was requested (e.g., providing final_answer), skip execution
    if action_name is None:
        result = {"skipped": True}
        state.last_result = result
        state.log_step("act", result)
        return result

    action_input = decision.get("action_input") or {}

    # 2. Unknown tool handling
    if action_name not in TOOLS:
        result = {
            "tool": action_name,
            "input": action_input,
            "output": None,
            "error": f"Unknown tool '{action_name}'. Available tools: {list(TOOLS.keys())}"
        }
        state.last_result = result
        state.log_step("act", result)
        return result

    tool_info = TOOLS[action_name]
    params_model = tool_info["params_model"]
    handler = tool_info["handler"]

    # 3. Validate input parameters against params_model
    try:
        validated_params = params_model.model_validate(action_input)
    except pydantic.ValidationError as val_err:
        result = {
            "tool": action_name,
            "input": action_input,
            "output": None,
            "error": str(val_err)
        }
        state.last_result = result
        state.log_step("act", result)
        return result

    # 4. Invoke handler with validated parameter fields
    try:
        output = handler(**validated_params.model_dump())
        result = {
            "tool": action_name,
            "input": action_input,
            "output": output,
            "error": None
        }
    except Exception as handler_err:
        result = {
            "tool": action_name,
            "input": action_input,
            "output": None,
            "error": str(handler_err)
        }

    state.last_result = result
    state.log_step("act", result)
    return result
