from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import llm


def test_generate_response_sends_memories_history_and_returns_reply(monkeypatch):
    completion = Mock()
    completion.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="You already reinstalled the drivers; next check temperatures."))])
    client = Mock()
    client.chat.completions = completion
    monkeypatch.setattr(llm, "Groq", lambda api_key: client)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    answer = llm.generate_response("Overheating again", ["Windows 11", "Reinstalled graphics drivers"], [{"role": "user", "content": "It overheats"}])
    assert "reinstalled" in answer
    kwargs = completion.create.call_args.kwargs
    assert kwargs["model"] == "test-model"
    assert "Reinstalled graphics drivers" in kwargs["messages"][0]["content"]
    assert kwargs["messages"][1] == {"role": "user", "content": "It overheats"}


def test_groq_api_failure_propagates_to_agent_fallback():
    client = Mock()
    client.chat.completions.create.side_effect = RuntimeError("offline")
    from agent import chat
    import agent
    agent.recall_memory = lambda customer_id, query: []
    agent.generate_response = lambda *args: (_ for _ in ()).throw(RuntimeError("offline"))
    agent.extract_customer_information = lambda message: None
    result = chat("alex", "Help")
    assert "trouble generating" in result["reply"]
    assert result["memories_used"] == []
    assert result["memory_saved"] is False
