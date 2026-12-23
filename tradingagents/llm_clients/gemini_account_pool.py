"""Multi-project Gemini/Vertex AI account routing.

Each account represents a GCP project/billing target. Credentials are resolved
by Google Application Default Credentials (ADC) and are never stored here.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class GeminiAccount:
    """A Vertex AI billing and endpoint target."""

    account_id: str
    project_id: str
    location: str = "us-central1"
    priority: int = 100
    budget_usd: Optional[float] = None
    reserve_usd: float = 0.0
    enabled: bool = True
    consumed_usd: float = 0.0
    state: str = "ACTIVE"

    @property
    def remaining_usd(self) -> Optional[float]:
        if self.budget_usd is None:
            return None
        return max(0.0, self.budget_usd - self.consumed_usd)

    def available(self) -> bool:
        if not self.enabled or self.state in {"DISABLED", "EXHAUSTED"}:
            return False
        remaining = self.remaining_usd
        return remaining is None or remaining > self.reserve_usd


@dataclass
class GeminiAccountPool:
    """Select healthy Gemini/Vertex AI billing targets in priority order."""

    accounts: List[GeminiAccount] = field(default_factory=list)

    @classmethod
    def from_environment(cls) -> "GeminiAccountPool":
        """Build a pool from JSON, with a single-project fallback.

        ``TRADINGAGENTS_GEMINI_ACCOUNTS`` accepts a JSON array, e.g.::

            [{"id":"gcp-01","project_id":"my-trial","budget_usd":300,
              "reserve_usd":25,"priority":1,"location":"us-central1"}]

        Credentials are intentionally rejected from this configuration. Vertex
        AI authentication is supplied by ADC at runtime.
        """
        raw = os.getenv("TRADINGAGENTS_GEMINI_ACCOUNTS")
        if raw:
            try:
                entries = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("TRADINGAGENTS_GEMINI_ACCOUNTS must be valid JSON") from exc
            if not isinstance(entries, list):
                raise ValueError("TRADINGAGENTS_GEMINI_ACCOUNTS must be a JSON array")
            accounts = [cls._from_mapping(item) for item in entries]
        else:
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            if not project_id:
                return cls([])
            accounts = [
                GeminiAccount(
                    account_id=os.getenv("TRADINGAGENTS_GEMINI_ACCOUNT", "default"),
                    project_id=project_id,
                    location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
                    priority=1,
                )
            ]

        accounts.sort(key=lambda account: (account.priority, account.account_id))
        return cls(accounts)

    @staticmethod
    def _from_mapping(item: Any) -> GeminiAccount:
        if not isinstance(item, dict):
            raise ValueError("Each Gemini account must be an object")
        missing = [key for key in ("id", "project_id") if not item.get(key)]
        if missing:
            raise ValueError(f"Gemini account missing required fields: {', '.join(missing)}")
        forbidden = {"api_key", "credentials", "service_account_key"}.intersection(item)
        if forbidden:
            raise ValueError("Gemini account configuration must not contain credentials")
        return GeminiAccount(
            account_id=str(item["id"]),
            project_id=str(item["project_id"]),
            location=str(item.get("location", "us-central1")),
            priority=int(item.get("priority", 100)),
            budget_usd=(float(item["budget_usd"]) if item.get("budget_usd") is not None else None),
            reserve_usd=float(item.get("reserve_usd", 0.0)),
            enabled=bool(item.get("enabled", True)),
        )

    def select(self, account_id: Optional[str] = None) -> GeminiAccount:
        """Select an explicit account or the highest-priority healthy account."""
        if account_id:
            for account in self.accounts:
                if account.account_id == account_id and account.available():
                    return account
            raise RuntimeError(f"Gemini account '{account_id}' is not available")

        for account in self.accounts:
            if account.available():
                return account
        raise RuntimeError("No healthy Gemini/Vertex AI account is available")

    def mark_exhausted(self, account_id: str) -> None:
        for account in self.accounts:
            if account.account_id == account_id:
                account.state = "EXHAUSTED"
                return

    def disable(self, account_id: str) -> None:
        for account in self.accounts:
            if account.account_id == account_id:
                account.enabled = False
                account.state = "DISABLED"
                return

    def record_usage(self, account_id: str, amount_usd: float) -> None:
        if amount_usd < 0:
            raise ValueError("usage amount must not be negative")
        for account in self.accounts:
            if account.account_id == account_id:
                account.consumed_usd += amount_usd
                remaining = account.remaining_usd
                if remaining is not None and remaining <= account.reserve_usd:
                    account.state = "EXHAUSTED"
                return
        raise KeyError(f"Unknown Gemini account: {account_id}")

    def status(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": account.account_id,
                "project_id": account.project_id,
                "location": account.location,
                "priority": account.priority,
                "state": account.state,
                "enabled": account.enabled,
                "budget_usd": account.budget_usd,
                "consumed_usd": account.consumed_usd,
                "remaining_usd": account.remaining_usd,
            }
            for account in self.accounts
        ]
