# MemeCode

**An open-source coding-agent project built around Memingo.**

MemeCode 2.0 begins a staged migration to a `.mgo`-first core. The new `src/memecode_core.mgo` provides dependency-free, read-only workspace commands without Python imports, PyTorch, or an AI provider. The existing Python agent remains available during migration because the current Memingo v0.2 interpreter itself is Python-based; a fully native runtime is a separate future project.

## Project status

**Status:** Early development — MVP foundation

- [x] Memingo policy core and Python host bridge (legacy path)
- [x] Memingo 2.0 read-only core preview (`src/memecode_core.mgo`)
- [x] Workspace-confined file operations and approval-gated edits
- [x] Approval-gated command execution
- [x] OpenAI-compatible tool-calling agent loop
- [x] Bounded review/repair, interactive chat, and opt-in task history
- [x] Read-only Git and public GitHub inspection
- [x] Approval-gated local branch creation and commits (no push)
- [x] One-command installers for Termux, Linux, macOS, and Windows

## Install

### Android / Termux

```sh
pkg update
pkg install python curl
curl -fsSL https://raw.githubusercontent.com/Reaccionador2Jeje/MemeCode/main/install.sh | sh
```

### Linux

Install Python 3.10+ with venv support, cURL, and tar, then run:

```sh
curl -fsSL https://raw.githubusercontent.com/Reaccionador2Jeje/MemeCode/main/install.sh | sh
```

### macOS

Install Python 3.10+, cURL, and tar. Homebrew users can run:

```sh
brew install python
```

Then run:

```sh
curl -fsSL https://raw.githubusercontent.com/Reaccionador2Jeje/MemeCode/main/install.sh | sh
```

The macOS/Linux installer places the command in `~/.local/bin`. If the installer says that directory is not on PATH, add it to your shell profile (zsh is the default on current macOS):

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

### Windows 10 / 11 (PowerShell)

Install Git for Windows and Python 3 first. During Python setup, enable **Add Python to PATH**. Open PowerShell and run:

```powershell
$installer = Join-Path $env:TEMP "memecode-install.ps1"
Invoke-WebRequest "https://raw.githubusercontent.com/Reaccionador2Jeje/MemeCode/main/install.ps1" -OutFile $installer
powershell -NoProfile -ExecutionPolicy Bypass -File $installer
```

The installer creates a private Python environment and adds MemeCode's command folder to your user PATH. Open a new terminal after installation if `memecode` is not found immediately.

The Unix installer downloads MemeCode directly with cURL; Git is not required. It first checks whether an existing `memingo` command can execute MemeCode's policy core and reuses it when compatible, avoiding a second Memingo download. If no compatible command is available, it downloads and installs the project's Memingo runtime in a private Python environment. Updates reuse the private environment. Windows continues to use the PowerShell installer.

## Run

From the folder you want MemeCode to work in:

```sh
cd /path/to/your/project
memecode
```

On Windows, use `cd C:\path\to\your\project` in PowerShell.

Useful commands on all platforms:

```text
memecode
memecode doctor
memecode neural --help
memecode-neural --list
memecode update
memecode uninstall
memecode "Inspect this project and explain its structure"
```

## Models and connections — free first

MemeCode starts without credentials and selects **AI Horde · Automatic** (`horde:auto`) by default. Type a task directly after opening MemeCode; there is no API-key, login or payment step. This is the officially supported anonymous AI Horde chat API, not an OpenCode client or proxy.

In the terminal UI type **`/models`**, **`/connections`** or **`/setup`** to choose a connection. Select **Ver modelos anónimos en línea** to fetch the volunteer network's current catalog and choose a specific tool-capable model. Automatic mode resolves an available coding model at the beginning of each task and keeps it for that task. The local Neural engine remains separate.

| Connection | Cost mode | Requirements |
| --- | --- | --- |
| AI Horde Automatic / online catalog | Free, anonymous community inference | Internet only; available volunteer model and quota |
| OpenRouter Free Router, Gemma 4 31B, Gemma 4 26B, any `:free` ID | Free variants, rate limited | OpenRouter API key |
| Groq GPT-OSS 20B, GPT-OSS 120B, Qwen 3.8 27B | Free account quota; must confirm no active billing | Groq Free API key |
| Ollama Qwen3 1.7B / 4B | Local, no per-token API fee | Running Ollama server and model already downloaded |
| OpenRouter Pro, OpenAI, Anthropic, Gemini, custom API | Paid or unverified; explicit opt-in | Provider credentials and exact model ID |

Use a provider account only if you are eligible under its terms. The installer never downloads model weights or creates accounts. AI Horde is an exception to hosted API keys; other hosted free providers need your own key. Free service quotas, availability and terms can change. In particular, a paid Groq account can charge for these same models. Neither a ChatGPT subscription nor a MemeCode installation includes paid API credits.

- **Anonymous service limitations:** AI Horde is delivered by volunteer workers. Anonymous requests have low priority and smaller input/output limits. Long coding tasks may need splitting. MemeCode does not silently retry a queued job or fall back to a paid model. Model availability and response quality are not guaranteed. Task text and tool results go to those workers; use only shareable projects and data.
- `/test` makes a real small text-only request to the active connection; `/status` shows its mode and endpoint without printing credentials.
- The free OpenRouter routes keep a zero prompt, completion and request price ceiling, even on compatibility retries. Quota errors stop the request; MemeCode does not automatically switch to a paid model.
- To select a paid/custom model, enable **Mostrar modelos Pro y conexiones personalizadas**, enter the model ID, and explicitly confirm possible charges.
- Credentials are saved per API endpoint in the private config and reused when switching between models of the same provider. The UI never fills a saved key into the visible input. Unused legacy OpenAI and OpenRouter default templates are migrated to AI Horde; existing user connections are preserved, but cost-unverified routes need opt-in.
- Hosted agents send task text and approved tool results to the selected API. With Ollama, install the model yourself (e.g. `ollama pull qwen3:1.7b`) and run its local server. MemeCode Neural remains independent.

The CLI supports the same menu and catalog:

```sh
memecode models
memecode --models --online
memecode setup
memecode --test-connection
```

Use `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` for provider-specific environment keys. Explicit environment URL/model overrides take priority; if using the generic `MEMECODE_API_KEY`, pair it with `MEMECODE_BASE_URL` so it cannot be forwarded automatically to other providers.

```dotenv
MEMECODE_API_KEY=""
MEMECODE_MODEL="horde:auto"
MEMECODE_BASE_URL="https://oai.aihorde.net/v1"
MEMECODE_ALLOW_PAID="0"
MEMECODE_CONFIRM_QUOTA="0"
MEMECODE_CONFIG_VERSION="2"
```

The private file is stored outside your project: `%APPDATA%/MemeCode/.env` on Windows, or `$XDG_CONFIG_HOME/memecode/.env` (default: `~/.config/memecode/.env`) on Linux, macOS and Termux. On Unix-like systems it has mode 0600. Never share or commit this file.

MemeCode supports OpenAI-compatible Chat Completions, native Anthropic Messages, and native Gemini generateContent. It retries incompatible optional request parameters, and clearly warns if a model only supports text rather than agent tools. See [docs/PROVIDERS.md](docs/PROVIDERS.md) for detailed configuration and diagnostics.

## Experimental local model: MemeCode Neural

The repository now includes an independent, experimental character/byte-level Transformer written in Python with PyTorch. It trains locally from JSONL prompt/response examples and does not call a model API.

Install the optional training dependency in an isolated environment:

```sh
python -m pip install -r requirements-neural.txt
```

Train the starter model:

```sh
python -m neural.train --steps 500
```

Generate a sample:

```sh
python -m neural.generate "¿Qué es Memingo?"
```

Add reviewed examples to `neural/dataset/examples.jsonl`, one JSON object per line with `prompt` and `response` string fields. Checkpoints are written under `neural/checkpoints/` and should remain local.

**Important status:** this is a research prototype with a tiny starter dataset. Its answers will be weak until it is trained on a much larger, carefully reviewed corpus. PyTorch is an optional dependency and may not be readily installable on Android/Termux. The regular `memecode` command continues to use its provider adapter. Neural is available separately through `memecode neural` or `memecode-neural`; it does not call a hosted provider. The Neural launcher is installed automatically, but PyTorch and a trained checkpoint are optional and are not bundled. Without a checkpoint, workspace commands such as listing and reading files still work; natural-language plan drafting requires a trained checkpoint. No API key is required for Neural.

### Run the local Neural agent

After installing MemeCode, open a project directory and run:

```sh
memecode neural --help
memecode neural --list
memecode neural --read README.md
```

You can also use its dedicated command:

```sh
memecode-neural --list
memecode-neural --draft "Create a small Python calculator"
```

To apply a reviewed plan saved as `plan.json`, first preview it and then explicitly confirm:

```sh
memecode-neural --apply-plan plan.json
memecode-neural --apply-plan plan.json --yes
```

The installer registers both launchers on Termux, Linux, macOS, and Windows. Neural works in the current directory as its workspace. Plan generation needs an available trained checkpoint; file listing/reading and plan validation do not require a model checkpoint.

## MemeCode 2.0 — Memingo core preview

Run the new read-only `.mgo` core from the project root:

```sh
MEMECODE_ACTION=status memingo run src/memecode_core.mgo
MEMECODE_ACTION=list memingo run src/memecode_core.mgo
MEMECODE_ACTION=read MEMECODE_PATH=README.md memingo run src/memecode_core.mgo
```

See [docs/MIGRATION_MEMINGO.md](docs/MIGRATION_MEMINGO.md) for scope and migration stages.

## Architecture

- `src/memecode_core.mgo`: new read-only MemeCode 2.0 core written in Memingo.
- `src/main.mgo` and `src/agent_core.mgo`: previous Memingo entry point and policy.
- `runtime/host_bridge.py`: workspace-scoped file and command bridge.
- `runtime/agent.py`: multi-protocol model adapters, compatibility fallbacks, tool loop, approvals, Git/GitHub tools, review cycle, chat, and history.
- `docs/PROVIDERS.md`: supported provider protocols, setup examples, and diagnostics.
- `install.sh`: cURL-based Termux, Linux, and macOS installer (Git not required).
- `runtime/tui.py`: Textual terminal interface, including interactive approval dialogs.
- `requirements.txt`: TUI dependency.
- `install.ps1`: Windows PowerShell installer.
- `docs/TERMUX.md`: Android installation guide.

## Safety

File edits display a diff and require approval. Commands require approval. Git commits and branch creation require approval and remain local; MemeCode does not push. The command bridge is **not an OS sandbox**: approved programs still run with your user permissions. Only use it in projects you trust.

## License

Apache License 2.0. See [LICENSE](LICENSE).


## MemeCode 2.0.1 — Memingo plan preview

The `.mgo` plan validator at `src/memecode_planner.mgo` accepts a JSON plan through `MEMECODE_PLAN_JSON`, validates paths and operation limits, and prints a preview. This stage is read-only: it does not create or replace files. See [docs/MEMINGO_PLANNER.md](docs/MEMINGO_PLANNER.md).

## Walletie compatibility

MemeCode's local coding-agent features remain independent of Walletie. Do not place wallet service credentials in the agent, local project files, or client configuration.

Walletie V1 currently accepts AtDev Cloud HS256 tokens only; other identity systems need the documented SSO bridge first. See the [Walletie integration matrix](https://github.com/Reaccionador2Jeje/Walletie/blob/main/docs/INTEGRATION_MATRIX.md).
