from __future__ import annotations

from typing import Any

from llm import generate_response
from memory import extract_customer_information, recall_memory, retain_memory


def chat(
    customer_id: str,
    message: str,
    conversation_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not customer_id or not customer_id.strip():
        return {"reply": "A customer ID is required to keep support history private.", "memories_used": [], "memory_saved": False}
    if not message or not message.strip():
        return {"reply": "Please enter a support question or describe the issue.", "memories_used": [], "memory_saved": False}

    memories = recall_memory(customer_id, message)
    try:
        reply = generate_response(message, memories, conversation_history)
    except Exception:
        reply = "I’m having trouble generating a support response right now. Please try again shortly."

    new_information = extract_customer_information(message)
    memory_saved = retain_memory(customer_id, new_information) if new_information else False
    return {"reply": reply, "memories_used": memories, "memory_saved": memory_saved}
