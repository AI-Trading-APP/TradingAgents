from typing import Any, Optional

from langchain_google_genai import ChatGoogleGenerativeAI

from .base_client import BaseLLMClient, normalize_content
from .gemini_account_pool import GeminiAccountPool
from .validators import validate_model


class NormalizedChatGoogleGenerativeAI(ChatGoogleGenerativeAI):
    """ChatGoogleGenerativeAI with normalized content output.

    Gemini 3 models return content as list of typed blocks.
    This normalizes to string for consistent downstream handling.
    """

    def invoke(self, input, config=None, **kwargs):
        return normalize_content(super().invoke(input, config, **kwargs))


class GoogleClient(BaseLLMClient):
    """Client for Google Gemini models, including Vertex AI project routing."""

    def __init__(self, model: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(model, base_url, **kwargs)
        self.account_pool = GeminiAccountPool.from_environment()
        self.selected_account = None

    def get_llm(self) -> Any:
        """Return configured Gemini client for the selected Vertex AI project."""
        self.warn_if_unknown_model()
        llm_kwargs = {"model": self.model}

        if self.base_url:
            llm_kwargs["base_url"] = self.base_url

        for key in ("timeout", "max_retries", "callbacks", "http_client", "http_async_client"):
            if key in self.kwargs:
                llm_kwargs[key] = self.kwargs[key]

        # A project explicitly selects the Vertex AI backend. This allows the
        # same ADC identity to route requests to separate GCP billing projects.
        account_id = self.kwargs.get("gemini_account_id")
        if self.account_pool.accounts:
            account = self.account_pool.select(account_id)
            self.selected_account = account
            llm_kwargs["project"] = account.project_id
            llm_kwargs["location"] = account.location
            llm_kwargs["vertexai"] = True
        else:
            # Preserve the existing Gemini Developer API behavior when no
            # Vertex project is configured.
            google_api_key = self.kwargs.get("api_key") or self.kwargs.get("google_api_key")
            if google_api_key:
                llm_kwargs["google_api_key"] = google_api_key

        # Map thinking_level to appropriate API param based on model.
        thinking_level = self.kwargs.get("thinking_level")
        if thinking_level:
            model_lower = self.model.lower()
            if "gemini-3" in model_lower:
                if "pro" in model_lower and thinking_level == "minimal":
                    thinking_level = "low"
                llm_kwargs["thinking_level"] = thinking_level
            else:
                llm_kwargs["thinking_budget"] = -1 if thinking_level == "high" else 0

        return NormalizedChatGoogleGenerativeAI(**llm_kwargs)

    def validate_model(self) -> bool:
        """Validate model for Google."""
        return validate_model("google", self.model)
