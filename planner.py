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
    min_spice: int = Field(default=1, ge=1, le=5)
    max_spice: int = Field(default=5, ge=1, le=5)


def plan(text):
    if not os.getenv("OPENAI_API_KEY"):
        return {}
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
                        "content": "Translate the meal request into search_restaurants filters. Use only explicit constraints. Use singular English dish name in query or empty for generic requests. INR per serving. ETA in minutes. Spice 1 mild to 5 hottest.",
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
        args = r.raise_for_status().json()["choices"][0]["message"]["tool_calls"][0][
            "function"
        ]["arguments"]
        return Plan.model_validate_json(args).model_dump(
            exclude_defaults=True, exclude_none=True
        )
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return {}
