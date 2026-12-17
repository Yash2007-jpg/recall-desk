from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

SYSTEM_PROMPT = """You are RecallDesk, a concise and practical customer support agent.
Use only the supplied customer memories and conversation history as facts about this customer. Never invent memories or claim an action was taken unless shown in context. Do not repeat troubleshooting steps the customer already tried; suggest a useful next step. If context is missing, ask a focused question."""


def generate_response(
    message: str,
    memories: list[str],
    conversation_history: list[dict[str, Any]] | None = None,
) -> str:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    client = Groq(api_key=api_key)
    context = "Recalled customer memories:\n" + ("\n".join(f"- {m}" for m in memories) if memories else "(none)")
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT + "\n\n" + context}]
    for item in conversation_history or []:
        role, content = item.get("role"), item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})
    result = client.chat.completions.create(model=model, messages=messages, temperature=0.3, max_tokens=500)
    reply = result.choices[0].message.content
    if not reply:
        raise RuntimeError("Groq returned an empty response")
    return reply.strip()
