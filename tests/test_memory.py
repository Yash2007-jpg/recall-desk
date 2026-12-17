from types import SimpleNamespace
from unittest.mock import Mock

import memory


def test_retain_memory_uses_hindsight_bank_and_content(monkeypatch):
    client = Mock()
    monkeypatch.setattr(memory, "initialize_memory", lambda: client)
    assert memory.retain_memory("alex", "Windows 11; laptop overheats") is True
    bank_id = memory._bank_id("alex")
    client.create_bank.assert_called_once()
    client.retain.assert_called_once_with(bank_id=bank_id, content="Windows 11; laptop overheats")
    client.close.assert_called_once()


def test_recall_memory_returns_actual_results(monkeypatch):
    client = Mock()
    client.recall.return_value = SimpleNamespace(results=[SimpleNamespace(text="Uses Windows 11"), SimpleNamespace(text=" ")])
    monkeypatch.setattr(memory, "initialize_memory", lambda: client)
    assert memory.recall_memory("alex", "OS") == ["Uses Windows 11"]
    client.recall.assert_called_once_with(bank_id=memory._bank_id("alex"), query="OS")


def test_customers_get_distinct_banks_and_no_cross_lookup(monkeypatch):
    client = Mock()
    client.recall.return_value = SimpleNamespace(results=[])
    monkeypatch.setattr(memory, "initialize_memory", lambda: client)
    assert memory._bank_id("alex") != memory._bank_id("sam")
    memory.recall_memory("alex", "laptop")
    memory.recall_memory("sam", "laptop")
    assert [call.kwargs["bank_id"] for call in client.recall.call_args_list] == [memory._bank_id("alex"), memory._bank_id("sam")]


def test_empty_recall(monkeypatch):
    client = Mock()
    client.recall.return_value = {"results": []}
    monkeypatch.setattr(memory, "initialize_memory", lambda: client)
    assert memory.recall_memory("alex", "laptop") == []


def test_memory_api_failures_are_reported_without_false_success(monkeypatch):
    client = Mock()
    client.create_bank.side_effect = RuntimeError("offline")
    client.get_bank.side_effect = RuntimeError("offline")
    monkeypatch.setattr(memory, "initialize_memory", lambda: client)
    assert memory.retain_memory("alex", "Windows 11") is False
    assert memory.recall_memory("alex", "OS") == []
