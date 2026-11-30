# Aether

Aether is an AI assistant developed by Sublayer AI. This repository prepares fine-tuning data and training scripts targeting **`Qwen/Qwen3.5-9B`**.

## Layout

```
prompts/aether_system.txt   # Aether system prompt
data/                       # Raw and prepared JSONL datasets
scripts/                    # Data generation and training utilities
requirements.txt
```

## Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## Generate seed conversations

`scripts/generate_seed_data.py` calls an **OpenAI-compatible** Chat Completions API and writes multi-turn Aether dialogues to `data/raw_aether.jsonl`.

Each line looks like:

```json
{"messages":[{"role":"system","content":"..."},{"role":"user","content":"..."},{"role":"assistant","content":"..."}],"chat_template_kwargs":{"enable_thinking":false}}
```

Assistant replies are validated so they do **not** mechanically print `1. INVESTIGATE` / `2. UNDERSTAND` / `3. STRATEGIZE` / `4. EXECUTE` headers.

### Option A — local Ollama

1. Install [Ollama](https://ollama.com/) and pull a strong chat model, for example:

```bash
ollama pull qwen2.5:14b
```

2. Ensure the Ollama server is running (default `http://localhost:11434`).

3. Generate 100 conversations (default):

```bash
# Windows PowerShell
$env:OPENAI_BASE_URL = "http://localhost:11434/v1"
$env:OPENAI_API_KEY = "ollama"
python scripts/generate_seed_data.py --model qwen2.5:14b --count 100
```

```bash
# macOS/Linux
export OPENAI_BASE_URL=http://localhost:11434/v1
export OPENAI_API_KEY=ollama
python scripts/generate_seed_data.py --model qwen2.5:14b --count 100
```

### Option B — any OpenAI-compatible API

```bash
export OPENAI_BASE_URL=https://api.openai.com/v1
export OPENAI_API_KEY=sk-...
python scripts/generate_seed_data.py --model gpt-4.1-mini --count 100
```

You can also pass `--base-url` and `--api-key` on the CLI instead of env vars.

### Useful flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--count` | `100` | Number of conversations to generate |
| `--model` | `qwen2.5:14b` | Teacher model id |
| `--min-turns` / `--max-turns` | `2` / `4` | User/assistant turn pairs per dialogue |
| `--output` | `data/raw_aether.jsonl` | Output path |
| `--append` / `--no-append` | append on | Append new rows to the output file (default). Use `--no-append` to overwrite. |
| `--workers` | `2` | Concurrent Ollama/API requests (`1` = serial). File writes are lock-protected and flushed per row. |
| `--seed` | `42` | RNG seed for category/scenario sampling |

## Target model

Downstream SFT/DPO training is intended for:

```text
Qwen/Qwen3.5-9B
```

Seed rows already include `"chat_template_kwargs": {"enable_thinking": false}` for Qwen3.5 chat templates.
