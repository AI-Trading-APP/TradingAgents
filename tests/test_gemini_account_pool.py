import json

import pytest

from tradingagents.llm_clients.gemini_account_pool import GeminiAccountPool


def test_single_project_fallback(monkeypatch):
    monkeypatch.delenv("TRADINGAGENTS_GEMINI_ACCOUNTS", raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "trial-project")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")

    pool = GeminiAccountPool.from_environment()

    account = pool.select()
    assert account.account_id == "default"
    assert account.project_id == "trial-project"
    assert account.location == "us-central1"


def test_priority_and_reserve_failover(monkeypatch):
    accounts = [
        {"id": "gcp-01", "project_id": "p1", "priority": 1, "budget_usd": 300, "reserve_usd": 25},
        {"id": "gcp-02", "project_id": "p2", "priority": 2, "budget_usd": 300, "reserve_usd": 25},
    ]
    monkeypatch.setenv("TRADINGAGENTS_GEMINI_ACCOUNTS", json.dumps(accounts))

    pool = GeminiAccountPool.from_environment()
    assert pool.select().account_id == "gcp-01"

    pool.record_usage("gcp-01", 275)
    assert pool.select().account_id == "gcp-02"


def test_explicit_account_selection(monkeypatch):
    monkeypatch.setenv(
        "TRADINGAGENTS_GEMINI_ACCOUNTS",
        json.dumps([
            {"id": "gcp-01", "project_id": "p1"},
            {"id": "gcp-02", "project_id": "p2"},
        ]),
    )

    pool = GeminiAccountPool.from_environment()
    assert pool.select("gcp-02").project_id == "p2"


def test_credentials_are_rejected(monkeypatch):
    monkeypatch.setenv(
        "TRADINGAGENTS_GEMINI_ACCOUNTS",
        json.dumps([{"id": "bad", "project_id": "p1", "api_key": "secret"}]),
    )

    with pytest.raises(ValueError, match="must not contain credentials"):
        GeminiAccountPool.from_environment()


def test_no_project_has_no_accounts(monkeypatch):
    monkeypatch.delenv("TRADINGAGENTS_GEMINI_ACCOUNTS", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

    pool = GeminiAccountPool.from_environment()

    assert pool.accounts == []
    with pytest.raises(RuntimeError, match="No healthy"):
        pool.select()
