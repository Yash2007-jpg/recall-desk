from __future__ import annotations

import hashlib
import os
import re
from typing import Any

from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()


def _config() -> tuple[str, str | None]:
    url = os.getenv("HINDSIGHT_API_URL", "https://api.hindsight.ai").strip()
    key = os.getenv("HINDSIGHT_API_KEY", "").strip() or None
    return url, key


def _bank_id(customer_id: str) -> str:
    """Map arbitrary customer IDs to safe, stable Hindsight bank IDs."""
    digest = hashlib.sha256(customer_id.encode("utf-8")).hexdigest()[:32]
    return f"recall-desk-{digest}"


def initialize_memory() -> Hindsight:
    """Return an authenticated Hindsight client; banks are created lazily."""
    url, key = _config()
    if not url:
        raise RuntimeError("HINDSIGHT_API_URL is not configured")
    if not key:
        raise RuntimeError("HINDSIGHT_API_KEY is not configured")
    return Hindsight(base_url=url, api_key=key)


def _ensure_bank(client: Hindsight, customer_id: str) -> str:
    bank_id = _bank_id(customer_id)
    try:
        client.create_bank(
            bank_id=bank_id,
            name="RecallDesk customer support",
            mission="Remember customer support context, device details, preferences, and troubleshooting already attempted.",
        )
    except Exception as exc:
        # The SDK's create call may report an already existing bank. Confirm it
        # exists before treating the operation as successful.
        try:
            client.get_bank(bank_id=bank_id)
        except Exception:
            raise exc
    return bank_id


def retain_memory(customer_id: str, information: str) -> bool:
    """Persist useful information in the customer's isolated Hindsight bank."""
    if not customer_id or not customer_id.strip() or not information or not information.strip():
        return False
    client = None
    try:
        client = initialize_memory()
        bank_id = _ensure_bank(client, customer_id.strip())
        client.retain(bank_id=bank_id, content=information.strip())
        return True
    except Exception:
        return False
    finally:
        if client is not None:
            client.close()


def _result_text(item: Any) -> str | None:
    value = item.get("text") if isinstance(item, dict) else getattr(item, "text", None)
    return value.strip() if isinstance(value, str) and value.strip() else None


def recall_memory(customer_id: str, query: str) -> list[str]:
    """Return relevant recalled memory text, or an empty list on no hits/error."""
    if not customer_id or not customer_id.strip() or not query or not query.strip():
        return []
    client = None
    try:
        client = initialize_memory()
        bank_id = _ensure_bank(client, customer_id.strip())
        response = client.recall(bank_id=bank_id, query=query.strip())
        items = response.get("results", []) if isinstance(response, dict) else getattr(response, "results", [])
        return [text for item in items if (text := _result_text(item))]
    except Exception:
        return []
    finally:
        if client is not None:
            client.close()


def extract_customer_information(message: str) -> str | None:
    """Keep explicit support context and preferences; avoid saving generic questions."""
    text = re.sub(r"\s+", " ", message).strip()
    if len(text) < 12:
        return None
    indicators = re.compile(
        r"\b(i (?:use|have|own|prefer|already|tried|reinstalled|installed|need)|"
        r"my (?:laptop|computer|pc|device|phone|account|windows|mac)|"
        r"i(?:'m| am) (?:using|on|having)|doesn't work|didn't work|keeps? (?:overheating|crashing))\b",
        re.I,
    )
    return text if indicators.search(text) else None
