from agent import chat


def test_chat_preserves_contract_and_reports_memory_outcomes(monkeypatch):
    import agent
    monkeypatch.setattr(agent, "recall_memory", lambda customer_id, query: ["Windows 11"])
    monkeypatch.setattr(agent, "generate_response", lambda message, memories, history: "Let's check temperatures.")
    monkeypatch.setattr(agent, "extract_customer_information", lambda message: "new support fact")
    monkeypatch.setattr(agent, "retain_memory", lambda customer_id, info: True)
    result = chat("alex", "My laptop is hot")
    assert result == {"reply": "Let's check temperatures.", "memories_used": ["Windows 11"], "memory_saved": True}
