# Gemini / Vertex AI multi-account routing

TradingAgents can route Gemini calls to multiple Google Cloud projects so separate Vertex AI billing/credit pools can be used without storing credentials in the repository.

## Authentication

Use Google Application Default Credentials (ADC):

```bash
gcloud auth application-default login
```

The configured identity must have permission to use Vertex AI in every configured project. The account pool only stores project IDs, locations and budget policy; it never stores API keys or service-account keys.

## Configuration

Set `TRADINGAGENTS_GEMINI_ACCOUNTS` to a JSON array:

```bash
export TRADINGAGENTS_GEMINI_ACCOUNTS='[
  {"id":"gcp-01","project_id":"my-trial-project","location":"us-central1","priority":1,"budget_usd":300,"reserve_usd":25},
  {"id":"gcp-02","project_id":"my-second-project","location":"us-central1","priority":2,"budget_usd":300,"reserve_usd":25}
]'
```

`priority` is ascending: lower values are preferred. `reserve_usd` prevents an account from being selected once its configured remaining budget reaches the reserve.

To force one account for a run, set `gemini_account_id` in the TradingAgents config or `TRADINGAGENTS_GEMINI_ACCOUNT` for the single-project fallback.

## Important billing behavior

The configured budget is a local routing guard, not a live Google Cloud billing meter. It must not be interpreted as Google's authoritative remaining credit balance. Runtime quota/resource-exhaustion handling and live billing telemetry are a follow-up capability.

When the configured local reserve is reached, the pool marks the account `EXHAUSTED` and selects the next healthy account. Accounts can also be disabled programmatically.

## Security

Never put any of these in `TRADINGAGENTS_GEMINI_ACCOUNTS`:

- API keys
- OAuth tokens
- service-account JSON
- private keys

Vertex AI project selection is done explicitly with `project` and `location`, which selects the Vertex AI backend in the consolidated `langchain-google-genai` integration. Credentials continue to come from ADC. See the LangChain Google integration documentation for current Vertex AI authentication behavior.
