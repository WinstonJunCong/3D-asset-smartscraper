import re
import json
import logging

import ollama

logger = logging.getLogger(__name__)

# ─── LLM Helpers ──────────────────────────────────────────────────────────────


def parse_json(content: str) -> dict | None:
    """Robustly extract JSON from an LLM response string."""
    start = content.find('{')
    end   = content.rfind('}') + 1
    if start == -1 or end == 0:
        return None

    raw = content[start:end]

    for attempt in [
        lambda s: json.loads(s),
        lambda s: json.loads(s.replace('\n', '\\n').replace('\r', '\\r')),
        lambda s: json.loads(re.sub(r'\*\*(.*?)\*\*', r'\1', s).replace('\n', '\\n')),
    ]:
        try:
            return attempt(raw)
        except json.JSONDecodeError:
            continue

    logger.debug(f"[parse_json] Failed to parse JSON from: {content}")
    return None


def call_llm(messages: list, model: str = 'qwen3:8b') -> str:
    """Single LLM call — returns the raw content string."""
    response = ollama.chat(model=model, messages=messages)
    return response['message']['content']
