"""Optional OpenAI-compatible search planner. Never expose mutations to the model."""

import os
import httpx
from pydantic import BaseModel, Field
from typing import Literal


class Plan(BaseModel):
    query: str = Field(default="", max_length=70)
    cuisine: str = Field(default="", max_length=50)
    min_rating: float = Field(default=0, ge=0, le=5)
    max_price: int | None = Field(default=None, gt=0)
    max_eta: int | None = Field(default=None, gt=0)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    min_spice: int = Field(default=0, ge=0, le=5)
    max_spice: int = Field(default=5, ge=0, le=5)


def plan(text, usage):
    if not os.getenv("OPENAI_API_KEY"):
        return {}
    # No pricing assumptions about a custom endpoint or model.
    usage.update(model_calls=1, cost_usd=None, input_tokens=None, output_tokens=None)
    try:
        r = httpx.post(
            os.getenv("MODEL_URL", "https://api.openai.com/v1/chat/completions"),
            timeout=10,
            headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
            json={
                "model": os.getenv("MODEL", "gpt-4.1-mini"),
                "messages": [
                    {
                        "role": "system",
                        "content": "Translate the meal request into search_restaurants filters. Use only explicit constraints. Use singular English dish name in query or empty for generic requests. INR per serving. ETA in minutes. Spice 0 mild to 5 hottest.",
                    },
                    {"role": "user", "content": text},
                ],
                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": "search_restaurants",
                            "parameters": Plan.model_json_schema(),
                        },
                    }
                ],
                "tool_choice": "required",
            },
        )
        response = r.raise_for_status().json()
        tokens = response.get("usage") or {}
        usage.update(
            input_tokens=tokens.get("prompt_tokens"),
            output_tokens=tokens.get("completion_tokens"),
        )
        try:
            usage["cost_usd"] = (
                tokens["prompt_tokens"]
                * float(os.environ["MODEL_INPUT_USD_PER_MILLION"])
                + tokens["completion_tokens"]
                * float(os.environ["MODEL_OUTPUT_USD_PER_MILLION"])
            ) / 1_000_000
        except (KeyError, TypeError, ValueError):
            pass
        if (
            response["choices"][0]["message"]["tool_calls"][0]["function"]["name"]
            != "search_restaurants"
        ):
            raise ValueError("Unsupported planner action")
        args = response["choices"][0]["message"]["tool_calls"][0]["function"][
            "arguments"
        ]
        return Plan.model_validate_json(args).model_dump(
            exclude_defaults=True, exclude_none=True
        )
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        usage["fallback"] = True
        return {}
