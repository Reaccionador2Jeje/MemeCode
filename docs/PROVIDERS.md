# Model providers and troubleshooting

## Free-first model catalog

Open MemeCode and use `/models`, `/connections` or `/setup`. Presets configure the exact API URL and model ID; only the user's API key (for keyed connections) is needed. The default is `horde:auto` (AI Horde anonymous), which works without registration or an API key. Free model availability is not guaranteed, and hosted APIs can have rate limits and eligibility restrictions.

| Mode | Models | Account / setup |
| --- | --- | --- |
| SIN CLAVE | `horde:auto`; models discovered live | [AI Horde chat API](https://haidra-org.github.io/AI-Horde/how-to/send_chat_completions/). No API key or account. |
| GRATIS | `openrouter/free`, `google/gemma-4-31b-it:free`, `google/gemma-4-26b-a4b-it:free`, other exact `:free` IDs | [OpenRouter keys](https://openrouter.ai/settings/keys) · [free models](https://openrouter.ai/collections/free-models/) |
| CUOTA FREE | `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` | [Groq keys](https://console.groq.com/keys) · [free-plan limits](https://console.groq.com/docs/rate-limits). Confirm you use a Free account with no billing. |
| LOCAL | `qwen3:1.7b`, `qwen3:4b` | [Ollama](https://ollama.com/library/qwen3), running on local port 11434 with the selected model downloaded. No hosted API key needed. |
| PRO / unknown | OpenRouter paid, OpenAI, Anthropic, Gemini, custom OpenAI-compatible API | Enable Pro explicitly and confirm possible costs. The model ID is chosen manually. |

### Anonymous AI Horde

The public chat front URL is `https://oai.aihorde.net/v1`. The official service accepts requests with no Authorization header; MemeCode never sends a saved key to it. Its public `GET /v1/models` endpoint supplies current worker/model availability. Automatic mode prioritizes coding/general-purpose models with tool calling and adequate context. The TUI has a **Ver modelos anónimos en línea** button; CLI users can use `memecode --models --online` or choose option `a` in setup.

The service is volunteer-powered, and anonymous users share lower-priority queues and free token allowances. No online worker or a busy queue can produce HTTP 403, 429 or 503. Try later, split your task or choose a different currently available model. This integration does not impersonate OpenCode or connect to its restricted free tier. AI Horde sends prompts and tool results to volunteer worker machines; do not use it with private projects or sensitive data. Anonymous completion output is bounded and long tool results are explicitly clipped; tool execution and file changes still use MemeCode's normal approvals.

### Keyed and local connections

OpenRouter free requests include a zero prompt, completion and per-request price limit; MemeCode never falls back to a paid model after a quota failure. The automatic router may choose a different free model between requests; for longer coding tasks use a fixed free model if available. Groq quotas depend on account status, and MemeCode cannot verify whether billing is enabled. Gemini can have account-dependent free quotas but is treated as cost-unverified in this catalog. The local options need sufficient RAM, disk space and CPU/GPU resources; MemeCode does not install or download Ollama automatically.

Use `memecode models` to list presets and `memecode setup` for the CLI chooser. Use `memecode --test-connection` to test from a regular terminal. To run a paid custom CLI override for one invocation, explicitly pass `--allow-paid` along with the model and URL. A quota preset requires confirmation via setup or `MEMECODE_CONFIRM_QUOTA=1` for a Free account.

An unused default from earlier releases migrates to AI Horde automatically. Deliberately selected connections and existing credentials are preserved. The selected connection and per-endpoint keys are stored in a private .env file. Changing providers will not copy the previous provider's saved key. A blank key field retains the key for the selected URL; use the forget-key checkbox to remove it. Environment credentials may still apply even after deleting a saved key. Prefer the provider-specific environment variables, or explicitly pair generic `MEMECODE_API_KEY` with `MEMECODE_BASE_URL`. Environment values take precedence. Existing paid configurations are preserved but blocked until enabled explicitly.

MemeCode selects its API protocol from the configured **API base URL**. Use the exact model identifier from the provider dashboard; a model's marketing name is not always its API ID.

## Supported protocols

### OpenAI-compatible Chat Completions

For OpenAI and compatible gateways such as OpenRouter, Groq, Together, and DeepSeek, use the API root supplied by that provider. Typical shape:

- Base URL: `https://api.example.com/v1`
- Model: the exact model slug from the provider
- API key: a key created with that provider

Do not append `/chat/completions` unless the provider explicitly tells you to use the full endpoint; MemeCode accepts either the API root or the complete endpoint.

### Anthropic Messages API

- Base URL: `https://api.anthropic.com/v1`
- Model: the exact Claude model ID enabled for the key
- API key: Anthropic API key

MemeCode uses the native Messages API and converts tool schemas and tool results to Anthropic's format.

### Google Gemini API

- Base URL: `https://generativelanguage.googleapis.com/v1beta`
- Model: the exact Gemini model ID enabled for the key, for example the current Flash or Pro model slug shown in Google AI Studio
- API key: Google AI Studio API key

MemeCode uses the native `generateContent` API and converts function declarations, calls, and results.

## Test before coding

1. Open MemeCode.
2. Type `/models` and select a preset; enter the provider key if required.
3. Save the connection and check the mode displayed at the top of the UI.
4. Type `/test` to send a real request (paid/custom connections may incur charges).

The connection test sends a small text-only request. It checks the endpoint, authentication, model access, and response format without running project tools.

## Common errors

| Error | What it usually means | What to check |
|---|---|---|
| HTTP 401 / 403 | Key missing, invalid, revoked, or lacking access | Create a key at the selected provider and ensure it belongs to that provider |
| HTTP 404 | Wrong endpoint or model ID | Check the API base URL and exact model slug |
| HTTP 400 / 422 | Unsupported request parameter or API format | MemeCode retries without optional temperature and, if needed, without tools |
| HTTP 429 | Rate limit, exhausted quota, or billing restriction | Check provider quota, billing, and rate limits |
| Empty response | Model returned no text or tool calls | Check model access, output limits, and provider status |
| Connection / timeout | Network, DNS, TLS, or provider outage | Check internet access and provider status |

## Tool-calling compatibility

MemeCode uses model tool/function calling to inspect and edit project files. Some models or low-cost inference routes only support plain text. MemeCode tries a compatible request without optional temperature, then retries without tools if the provider rejects tool calling.

In text-only fallback mode, MemeCode displays a warning and does **not** claim that it edited files or ran commands. Choose a tool-capable model/route to use the full coding-agent workflow.

## Security

Keep API keys in MemeCode's private configuration file. Do not paste keys into source files, issue reports, screenshots, or public repositories. A connection test never prints the key.
