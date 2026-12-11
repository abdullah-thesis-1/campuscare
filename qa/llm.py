"""Optional large-language-model helper (constitution Art. 10: AI governance).

The pipeline works fully without an LLM: every agent has deterministic rules. With `--llm` and a
GITHUB_TOKEN (GitHub Models, free tier) the requirement and test-design agents ask the model for
extra open questions and scenarios. Model output is treated as a draft: it is validated, tagged
`source: llm`, and still passes through the human gates. Confidential text is never sent.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

ENDPOINT = os.environ.get("CC_LLM_ENDPOINT", "https://models.github.ai/inference/chat/completions")
MODEL = os.environ.get("CC_LLM_MODEL", "openai/gpt-4o-mini")
TIMEOUT = 30


class LLMUnavailable(Exception):
    pass


def available() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN"))


def ask_json(system: str, prompt: str) -> Any:
    """Send one prompt and parse the first JSON value in the answer. Raises LLMUnavailable."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise LLMUnavailable("GITHUB_TOKEN is not set")
    try:
        r = requests.post(
            ENDPOINT,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "model": MODEL,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system + " Reply with JSON only."},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, KeyError, ValueError) as err:
        raise LLMUnavailable(str(err)) from err
    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    if not match:
        raise LLMUnavailable("The model did not return JSON")
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError as err:
        raise LLMUnavailable(f"Invalid JSON from the model: {err}") from err


def model_name() -> str:
    return MODEL
