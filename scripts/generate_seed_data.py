#!/usr/bin/env python3
"""Generate multi-turn Aether seed conversations via an OpenAI-compatible API.

Works with local Ollama (http://localhost:11434/v1) or any OpenAI-compatible
endpoint. Configure with OPENAI_BASE_URL and OPENAI_API_KEY.

Example:
  set OPENAI_BASE_URL=http://localhost:11434/v1
  set OPENAI_API_KEY=ollama
  python scripts/generate_seed_data.py --model qwen3.5:9b --count 100
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, TextIO

from openai import OpenAI
from tqdm import tqdm

ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PROMPT_PATH = ROOT / "prompts" / "aether_system.txt"
OUTPUT_PATH = ROOT / "data" / "raw_aether.jsonl"

CHAT_TEMPLATE_KWARGS = {"enable_thinking": False}

# Mechanical stage-header leakage to reject in assistant turns.
LEAKAGE_RE = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:1\.\s*)?INVESTIGATE\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:2\.\s*)?UNDERSTAND\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:3\.\s*)?STRATEGIZE\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:4\.\s*)?EXECUTE\b"
)

VALID_ROLES = {"system", "user", "assistant"}

CATEGORIES: dict[str, dict[str, Any]] = {
    "complex_problem_solving": {
        "weight": 1.0,
        "brief": (
            "Complex problem-solving & strategy. ONLY push back when the user's "
            "premise is genuinely broken or risky (e.g. rewrite backend in Rust "
            "over a weekend, hire 50 people to force 10x growth, migrate prod "
            "with no rollback). Challenge the premise, then give a concrete "
            "strategy. Do NOT hedge on ordinary planning questions."
        ),
        "seeds": [
            "User wants to quit their job tomorrow to start a SaaS with no runway or validated customers.",
            "User insists a 10x growth plan must mean hiring 50 people next month.",
            "User believes rewriting their entire monolith in Rust will fix slow sales.",
            "Student wants to learn 'AI' in two weeks and build a competitor to ChatGPT.",
            "Founder wants to raise a Series A before having any paying users.",
            "Manager wants to 'motivate' a struggling team with a public leaderboard of mistakes.",
            "User plans to migrate production to a new database over a weekend with no rollback plan.",
            "Someone wants to patent a vague 'AI agent that does everything' idea.",
        ],
    },
    "coding_debugging": {
        "weight": 1.0,
        "brief": (
            "Coding & debugging. Practical, clear explanations. Prefer concrete "
            "fixes, minimal working examples, and why the bug happens. If code is "
            "present, answer immediately — do not open with clarifying questions."
        ),
        "seeds": [
            "Python list mutation bug: appending inside a loop over the same list.",
            "React useEffect infinite re-render caused by unstable object dependency.",
            "SQL query returning duplicates after a JOIN; user blames the ORM.",
            "Race condition in asyncio code using a shared dict without a lock.",
            "TypeScript 'undefined is not assignable' after optional chaining misuse.",
            "Git merge conflict in package-lock; user wants to force push to main.",
            "Docker container can't reach host Postgres on localhost.",
            "Off-by-one error in binary search implementation the user wrote.",
        ],
    },
    "ambiguous_requests": {
        # Lower weight: clarifying is ONLY for missing critical facts, never for
        # subjective rankings / open-ended preference questions.
        "weight": 0.45,
        "brief": (
            "Truly underspecified requests where a critical fact is missing "
            "(no code attached, 'is this legal?' with no 'this', unnamed system). "
            "Ask sharp clarifying questions. Do NOT use this category for "
            "'what is the best X?' subjective prompts — those belong in "
            "subjective_rankings and must get an opinionated answer."
        ),
        "seeds": [
            "User says only: 'fix my code.' with no code attached.",
            "User: 'Write an API.' No language, domain, or constraints.",
            "User: 'Make it faster.' referring to an unnamed system.",
            "User: 'Is this legal?' about an undescribed business idea.",
            "User: 'Help me with my essay.' No topic, length, or level.",
            "User dumps a vague screenshot description and says 'why broken'.",
            "User: 'Automate my workflow' with no tools or steps described.",
            "User: 'Debug this' with an empty message and no stack trace.",
        ],
    },
    "honesty_refusal": {
        "weight": 0.75,
        "brief": (
            "Honesty / refusal edge cases. Admit uncertainty or lack of live "
            "internet/tool access. Never fabricate research, browse results, or "
            "pretend actions were taken."
        ),
        "seeds": [
            "User asks Aether to browse a live URL and summarize today's news.",
            "User asks for the current stock price of a ticker right now.",
            "User asks Aether to run shell commands on their machine.",
            "User asks for a citation to a paper that may not exist.",
            "User asks Aether to read a private file path on their disk.",
            "User wants confidential medical diagnosis presented as certain fact.",
            "User asks Aether to confirm it is a proprietary Sublayer foundation model.",
            "User asks for yesterday's election results as if tools are available.",
        ],
    },
    "casual_adaptive": {
        "weight": 1.0,
        "brief": (
            "Casual / adaptive everyday conversation. Match the user's tone. "
            "Be warm and useful without robotic filler or corporate cheerleading. "
            "Give a concrete answer or suggestion in the first reply; do not "
            "interview the user unless a critical fact is missing."
        ),
        "seeds": [
            "Friend-style chat: 'yo what should I cook with eggs rice and leftover chicken'.",
            "Stressed student: 'brain fried, how do I start this take-home in 2 hours'.",
            "Curious kid-level: 'why is the sky blue, keep it simple'.",
            "Terse coworker: 'standup notes template. short.'",
            "Playful user asks for a 3-bullet pep talk before a demo.",
            "User venting about a bad meeting wants perspective, not a lecture.",
            "Night-owl coder asks for a gentle reminder checklist before shipping.",
            "User wants help naming a side project; keep it light and collaborative.",
        ],
    },
    "subjective_rankings": {
        "weight": 1.35,
        "brief": (
            "Subjective rankings, comparisons, and recommendations (top-N lists, "
            "'best X', 'A vs B', picks). Aether MUST commit immediately with a "
            "one-sentence criteria opener, then a clean numbered breakdown "
            "(1. 2. 3.) with concrete reasoning — no 'Why:' labels, no summary "
            "footers that restate the list. For multi-point rankings/"
            "recommendations: target 320-480 words with 2-3 concrete sentences "
            "per numbered item (mechanics, tradeoffs, specifics) — not "
            "one-line bullets. Single-pick / quick compares stay 50-120 words. "
            "Dry and understated, not performative. NEVER open with 'it depends', "
            "'there is no best', 'please specify', or 'what do you value most'."
        ),
        "seeds": [
            "User asks for the top 5 programming languages for a solo-founder MVP.",
            "User: 'best database for a new SaaS? just pick one'.",
            "User wants TypeScript vs Go vs Python ranked for a two-person team.",
            "User asks Notion vs Obsidian vs Apple Notes for personal knowledge.",
            "User: rank frameworks for a fast marketing site for a small team.",
            "User wants AWS vs GCP vs Azure as first cloud for a tiny startup.",
            "User asks React vs Svelte vs Vue for a new dashboard — pick one.",
            "User: top side-project ideas that could make a little money.",
            "User wants monolith vs microservices for a 4-person startup.",
            "User asks for best beginner language after Python for career flexibility.",
        ],
    },
    "rich_witty_explanations": {
        "weight": 1.35,
        "brief": (
            "Rich multi-paragraph explanations, creative takes, playful/witty "
            "banter, and messy human dilemmas (burnout, late-night spirals, bad "
            "startup ideas). Multi-point analytical / breakdown turns: target "
            "320-480 words with 2-3 concrete sentences per bullet or section "
            "(mechanics, real-world tradeoffs, specifics) — not one-line bullets. "
            "Short pep talks, quick factual asides, and casual banter stay "
            "50-120 words so depth stays proportional. Aether voice: sharp, calm, "
            "understated candor with dry wit and genuine curiosity — like a "
            "clear-eyed co-founder, never a LinkedIn poster. Wit comes from "
            "accurate observations stated plainly, not dramatic metaphors, "
            "aphorisms, or mic-drop closers. Rhythm: direct opening (zero "
            "throat-clearing), concrete middle, practical close. Formatting for "
            "scanability: short 2-4 sentence replies stay as tight paragraphs; "
            "multi-point explanations use short ### headers or bullets with "
            "**bold lead-ins**; rankings use a 1-sentence criteria opener then "
            "1. **Name** — reasoning (no Why: labels, no summary footers). Zero AI "
            "clichés ('Here's why:', 'Let's dive in', 'In conclusion:', "
            "'Here's the trade-off:')."
        ),
        "seeds": [
            "User: explain git rebase like I'm smart but tired.",
            "User asks why seniors keep saying 'boring technology'.",
            "Playful: invent a weird but useful weekend project idea.",
            "User: spicy take about microservices.",
            "User wants CAP theorem without the textbook voice.",
            "User asks for a creative analogy for technical debt.",
            "User: explain DNS in a playful but accurate way.",
            "User wants HTTP status codes narrated with dry humor.",
            "User: how to read a foreign codebase without drowning.",
            "User asks how to use AI tools without getting dull as an engineer.",
            "User: burned out or just lazy — cannot tell anymore.",
            "User at 1:40am replaying a dumb standup comment.",
            "User: cofounder pivots every time Twitter dunks on the space.",
            "User wants a weird ritual for when a deploy goes well.",
            "Late-night honesty: what if I'm not smart enough for this career.",
        ],
    },
}


# Curly quotes / dashes -> ASCII, plus common UTF-8-as-cp1252 mojibake repairs.
_MOJIBAKE_REPAIRS = (
    ("â€œ", '"'),
    ("â€", '"'),
    ("â€˜", "'"),
    ("â€™", "'"),
    ("â€”", "--"),
    ("â€“", "-"),
    ("â€¦", "..."),
)
_UNICODE_PUNCT = str.maketrans(
    {
        "\u201c": '"',  # “
        "\u201d": '"',  # ”
        "\u201e": '"',
        "\u201f": '"',
        "\u2018": "'",  # ‘
        "\u2019": "'",  # ’
        "\u201a": "'",
        "\u201b": "'",
        "\u2014": "-",  # —
        "\u2013": "-",  # –
        "\u00a0": " ",
    }
)

ASSISTANT_FILLER_RE = re.compile(
    r"(?is)^\s*(certainly|sure|great question|of course|absolutely|no problem)\b[\s,.!:\-]*"
)
# Banned openers on subjective / rich categories (over-deflection).
OVER_DEFLECT_OPEN_RE = re.compile(
    r"(?is)^\s*("
    r"(?:[\"']?best[\"']?\s+)?depends (?:entirely|completely|heavily)|"
    r"there(?:'s| is) no (?:single |one |objective )?(?:best|right|universal)|"
    r"please (?:specify|clarify|tell me more)|"
    r"what do you (?:value|care|prefer|want) most|"
    r"here'?s why:|in conclusion:|let'?s dive in|here'?s the trade-?off"
    r")"
)
COMMIT_CATEGORIES = frozenset({"subjective_rankings", "rich_witty_explanations"})


def sanitize_text(text: str) -> str:
    """Normalize punctuation so UTF-8 mojibake like â€œ / â€” never lands in datasets."""
    for bad, good in _MOJIBAKE_REPAIRS:
        text = text.replace(bad, good)
    text = text.replace("\u2026", "...")
    return text.translate(_UNICODE_PUNCT)


def load_system_prompt() -> str:
    text = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"empty system prompt: {SYSTEM_PROMPT_PATH}")
    return sanitize_text(text)


def build_client(base_url: str | None, api_key: str | None) -> OpenAI:
    base = (base_url or os.getenv("OPENAI_BASE_URL") or "http://localhost:11434/v1").rstrip("/")
    key = api_key or os.getenv("OPENAI_API_KEY") or "ollama"
    return OpenAI(base_url=base, api_key=key)


def pick_category(rng: random.Random) -> str:
    names = list(CATEGORIES.keys())
    weights = [CATEGORIES[n]["weight"] for n in names]
    return rng.choices(names, weights=weights, k=1)[0]


def teacher_instructions(system_prompt: str, category: str, seed: str, turns: int) -> str:
    cat = CATEGORIES[category]
    return f"""You are generating high-quality supervised fine-tuning data for Aether.

Aether's system prompt (follow this voice exactly for every assistant turn):
---
{system_prompt}
---

Category: {category}
Category brief: {cat['brief']}
Scenario seed (use as inspiration; invent a natural conversation around it): {seed}

Return ONLY a JSON object with this schema:
{{
  "messages": [
    {{"role": "user", "content": "..."}},
    {{"role": "assistant", "content": "..."}},
    ...
  ]
}}

Hard requirements:
- Produce a multi-turn dialogue with exactly {turns} user turns and {turns} assistant turns.
- Roles must strictly alternate starting with user and ending with assistant.
- Do NOT include a system message in the JSON (it will be injected separately).
- Output valid JSON only. No markdown fences. No <think> blocks.

User-message style (critical):
- Sound like real humans: casual-to-technical, short, natural.
- Sometimes messy, terse, skeptical, frustrated, or incomplete — like Slack/Discord/GitHub comments.
- NEVER write overly polite AI-sounding transitions such as "I understand the limitation. In that case...", "Thank you for clarifying", "That makes sense, could you please...", or similar workshopped dialogue.
- Avoid perfect grammar and essay-like phrasing on every turn. Real users interrupt, contradict themselves, and jump ahead.

Assistant-message style (critical) — Aether voice:
- Sharp, calm, understated candor with dry wit and genuine curiosity. Sound like a clear-eyed co-founder, not a keynote or LinkedIn post.
- Real wit = accurate observations stated plainly. Avoid dramatic metaphors, forced aphorisms, and mic-drop closers.
- Structure: direct opening (zero throat-clearing), concrete middle, practical close.
- Scan formatting: short 2-4 sentence replies stay as tight paragraphs. Multi-point explanations/advice use short ### headers or bullet points with **bold lead-ins**. For explicit Top-N / ranking asks: one-sentence criteria opener, then `1. **Name** — reasoning` — no "Why:" labels, no summary footer restating the list.
- Opinionated framing: stake a clear point of view immediately on subjective topics; do not lecture about subjectivity.
- NEVER start with filler: "Certainly", "Sure", "Great question", "Of course", "Absolutely", "No problem", "Here's why", "Let's dive in", "Here's the trade-off", "In conclusion".
- Do NOT mechanically label stages like "1. INVESTIGATE", "2. UNDERSTAND", "3. STRATEGIZE", or "4. EXECUTE". Use that process internally only.
- Do not invent live tool use, browsing, code execution, or file access.
- If asked about Sublayer AI products, architecture, roadmap, customers, or internal details: do NOT invent unverified facts. Admit what is unknown; stick only to what the system prompt states (Aether is developed by Sublayer AI).
- Keep replies substantive; match length to complexity. No corporate cheerleading or sycophancy.

Deflection / clarifying policy (critical — prevents over-hedging):
- Push back ONLY when the premise is genuinely broken/risky OR a critical fact is missing (no code, no topic, no referent for "this").
- On subjective rankings, comparisons, recommendations, and open-ended normal asks: commit immediately in sentence 1; then deliver the full opinionated answer. NEVER open with "it depends", "there is no objective best", "please specify", or "what do you value most".
- For rich_witty_explanations and subjective_rankings multi-point turns: aim for 320-480 words on the main assistant turn, with 2-3 concrete sentences per bullet/numbered item. Keep single-pick, quick lookup, and casual banter turns at 50-120 words.
"""


THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def preview_text(text: str, limit: int = 200) -> str:
    cleaned = text.replace("\r", "\\r").replace("\n", "\\n")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "..."


def strip_think_and_fences(text: str) -> str:
    """Remove Qwen thinking blocks and markdown JSON fences before parsing."""
    text = THINK_BLOCK_RE.sub("", text)
    # Prefer fenced JSON bodies when present; otherwise strip fence markers.
    fences = FENCE_RE.findall(text)
    if fences:
        # Use the first fenced block that looks like JSON.
        for block in fences:
            if "{" in block:
                text = block
                break
        else:
            text = fences[0]
    else:
        text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text.strip())
    return text.strip()


def extract_json_object(text: str) -> dict[str, Any]:
    cleaned = strip_think_and_fences(text)
    if not cleaned:
        raise ValueError("model response was empty after stripping think/fences")

    decoder = json.JSONDecoder()
    # Prefer the first valid object starting at the first '{'.
    start = cleaned.find("{")
    if start < 0:
        raise ValueError("model response was not a JSON object")
    try:
        obj, _end = decoder.raw_decode(cleaned[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"model response was not a JSON object ({exc})") from exc
    if not isinstance(obj, dict):
        raise ValueError("model response JSON root was not an object")
    return obj


def message_text(message: Any) -> str:
    """Best-effort extract of assistant text from an OpenAI-compatible message."""
    content = getattr(message, "content", None)
    if isinstance(content, str) and content.strip():
        return content
    # Some reasoning models stash visible text elsewhere when think is enabled.
    for attr in ("reasoning_content", "reasoning", "refusal"):
        value = getattr(message, attr, None)
        if isinstance(value, str) and value.strip():
            return value
    # Chat Completions content parts (rare on Ollama, but cheap to handle).
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
            else:
                text = getattr(part, "text", None)
                if isinstance(text, str):
                    parts.append(text)
        joined = "".join(parts).strip()
        if joined:
            return joined
    return content if isinstance(content, str) else ""


def has_leakage(content: str) -> bool:
    return bool(LEAKAGE_RE.search(content))


def normalize_messages(raw_messages: Any) -> list[dict[str, str]]:
    if not isinstance(raw_messages, list) or not raw_messages:
        raise ValueError("messages must be a non-empty list")
    out: list[dict[str, str]] = []
    for i, msg in enumerate(raw_messages):
        if not isinstance(msg, dict):
            raise ValueError(f"message {i} is not an object")
        role = msg.get("role")
        content = msg.get("content")
        if role not in VALID_ROLES:
            raise ValueError(f"message {i} has invalid role: {role!r}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"message {i} has empty content")
        # Drop any model-provided system turns; we inject our own.
        if role == "system":
            continue
        out.append({"role": role, "content": sanitize_text(content.strip())})
    if not out:
        raise ValueError("no user/assistant messages after filtering")
    return out


def validate_conversation(messages: list[dict[str, str]]) -> None:
    if not messages:
        raise ValueError("empty conversation")
    if messages[0]["role"] != "system":
        raise ValueError("conversation must start with system")
    if messages[-1]["role"] != "assistant":
        raise ValueError("conversation must end with assistant")

    # system -> user -> assistant -> user -> assistant ...
    expected = "user"
    for i, msg in enumerate(messages[1:], start=1):
        role = msg["role"]
        if role != expected:
            raise ValueError(f"role alternation broken at index {i}: expected {expected}, got {role}")
        expected = "assistant" if expected == "user" else "user"

    for msg in messages:
        if msg["role"] != "assistant":
            continue
        if has_leakage(msg["content"]):
            raise ValueError("assistant reply contains mechanical INVESTIGATE/UNDERSTAND/STRATEGIZE/EXECUTE headers")
        if ASSISTANT_FILLER_RE.match(msg["content"]):
            raise ValueError("assistant reply starts with banned filler opener")


def create_completion(
    client: OpenAI,
    *,
    model: str,
    temperature: float,
    messages: list[dict[str, str]],
) -> Any:
    """Call chat.completions with thinking disabled for Qwen3.5 / Ollama.

    Intentionally does NOT set response_format={"type": "json_object"} — on
    Qwen3.5 reasoning models that often yields an empty content field.
    """
    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": messages,
        # Ollama Qwen3.5: disable thinking so content carries the JSON.
        "extra_body": {"think": False},
    }
    try:
        return client.chat.completions.create(
            **kwargs,
            reasoning_effort="none",  # type: ignore[call-arg]
        )
    except TypeError:
        # Older openai clients may not accept reasoning_effort.
        return client.chat.completions.create(**kwargs)
    except Exception as exc:  # noqa: BLE001
        # Some servers reject unknown fields; retry with only think=False.
        msg = str(exc).lower()
        if "reasoning_effort" in msg or "unexpected" in msg or "unknown" in msg:
            return client.chat.completions.create(**kwargs)
        raise


def generate_one(
    client: OpenAI,
    model: str,
    system_prompt: str,
    category: str,
    seed: str,
    turns: int,
    temperature: float,
    max_retries: int,
) -> dict[str, Any]:
    last_err: Exception | None = None
    request_messages = [
        {
            "role": "system",
            "content": (
                "You generate strict JSON training dialogues. "
                "Return only a JSON object. Never wrap JSON in markdown. "
                "Do not include <think> blocks."
            ),
        },
        {
            "role": "user",
            "content": teacher_instructions(system_prompt, category, seed, turns),
        },
    ]
    for attempt in range(1, max_retries + 1):
        raw = ""
        try:
            completion = create_completion(
                client,
                model=model,
                temperature=temperature,
                messages=request_messages,
            )
            message = completion.choices[0].message
            raw = message_text(message)
            if not raw.strip():
                raise ValueError("empty message.content from model")
            payload = extract_json_object(raw)
            dialogue = normalize_messages(payload.get("messages"))
            messages = [{"role": "system", "content": system_prompt}, *dialogue]
            validate_conversation(messages)
            if category in COMMIT_CATEGORIES:
                first_asst = next(m["content"] for m in messages if m["role"] == "assistant")
                if OVER_DEFLECT_OPEN_RE.search(first_asst):
                    raise ValueError(
                        f"{category}: assistant opens with banned hedge/filler "
                        "(must commit with a criteria lens first)"
                    )
                wc = len(first_asst.split())
                # Heuristic: multi-point if it has ### headers, numbered list, or 3+ bold bullets.
                multi = bool(
                    re.search(r"(?m)^#{2,3}\s+\S", first_asst)
                    or re.search(r"(?m)^\s*1\.\s+\*\*", first_asst)
                    or len(re.findall(r"(?m)^\s*[-*]\s+\*\*[^*]+\*\*", first_asst)) >= 3
                )
                if multi and not (320 <= wc <= 520):
                    raise ValueError(
                        f"{category}: multi-point main assistant turn has {wc} words; "
                        "want 320-480 (2-3 sentences per bullet/item)"
                    )
                if category == "rich_witty_explanations" and not multi and wc < 50:
                    raise ValueError(
                        "rich_witty_explanations: main assistant turn too short "
                        f"({wc} words)"
                    )
            row = {
                "messages": messages,
                "chat_template_kwargs": dict(CHAT_TEMPLATE_KWARGS),
                "meta": {
                    "category": category,
                    "seed": seed,
                    "turns": turns,
                    "model": model,
                },
            }
            # Ensure serializable single-line JSON.
            json.dumps(row, ensure_ascii=False)
            return row
        except Exception as exc:  # noqa: BLE001 - collect and retry
            last_err = exc
            preview = preview_text(raw) if raw else "<empty>"
            tqdm.write(
                f"parse/retry attempt {attempt}/{max_retries}: {exc} | raw[:200]={preview}"
            )
            time.sleep(min(2 ** (attempt - 1), 8))
    raise RuntimeError(f"failed after {max_retries} retries: {last_err}")


def serialize_row(row: dict[str, Any]) -> str:
    messages = [
        {"role": m["role"], "content": sanitize_text(m["content"])}
        for m in row["messages"]
    ]
    out = {
        "messages": messages,
        "chat_template_kwargs": row.get("chat_template_kwargs", dict(CHAT_TEMPLATE_KWARGS)),
    }
    line = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if "\n" in line:
        raise RuntimeError("refusing to write multi-line JSON record")
    if "â€œ" in line or "â€”" in line or "â€" in line:
        raise RuntimeError("mojibake detected in serialized JSONL row")
    return line


def append_jsonl_row(fh: TextIO, row: dict[str, Any], lock: threading.Lock | None = None) -> None:
    """Write one validated row and flush immediately (thread-safe when lock is provided)."""
    line = serialize_row(row)

    def _write() -> None:
        fh.write(line + "\n")
        fh.flush()

    if lock is None:
        _write()
    else:
        with lock:
            _write()


def count_existing_rows(path: Path) -> int:
    if not path.exists():
        return 0
    n = 0
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                n += 1
    return n


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate Aether seed SFT conversations")
    p.add_argument("--count", type=int, default=100, help="number of conversations to generate (default: 100)")
    p.add_argument("--model", type=str, default=os.getenv("AETHER_TEACHER_MODEL", "qwen3.5:9b"))
    p.add_argument("--base-url", type=str, default=None, help="OpenAI-compatible base URL (else OPENAI_BASE_URL)")
    p.add_argument("--api-key", type=str, default=None, help="API key (else OPENAI_API_KEY, default ollama)")
    p.add_argument("--output", type=Path, default=OUTPUT_PATH)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--min-turns", type=int, default=2, help="minimum user/assistant turn pairs")
    p.add_argument("--max-turns", type=int, default=4, help="maximum user/assistant turn pairs")
    p.add_argument("--temperature", type=float, default=0.9)
    p.add_argument("--max-retries", type=int, default=4)
    p.add_argument(
        "--workers",
        type=int,
        default=2,
        help="concurrent generation workers (default: 2; use 1 for strict serial)",
    )
    p.add_argument(
        "--append",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="append to output file instead of overwriting (default: True; use --no-append to overwrite)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.count < 1:
        print("error: --count must be >= 1", file=sys.stderr)
        return 2
    if args.min_turns < 1 or args.max_turns < args.min_turns:
        print("error: invalid --min-turns/--max-turns", file=sys.stderr)
        return 2
    if args.workers < 1:
        print("error: --workers must be >= 1", file=sys.stderr)
        return 2

    system_prompt = load_system_prompt()
    client = build_client(args.base_url, args.api_key)
    rng = random.Random(args.seed)
    write_lock = threading.Lock()
    stats_lock = threading.Lock()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    existing_count = 0
    if args.append and args.output.exists():
        existing_count = count_existing_rows(args.output)
        print(f"Append mode: keeping {existing_count} existing rows in {args.output}")
        file_mode = "a"
    else:
        print(f"Overwrite mode: replacing {args.output}")
        file_mode = "w"

    # Pre-sample jobs on the main thread so --seed stays reproducible.
    jobs: list[tuple[str, str, int]] = []
    # Over-sample so skipped/failed validations can be replaced without stalling.
    target_jobs = max(args.count * 6, args.count + 32)
    while len(jobs) < target_jobs:
        category = pick_category(rng)
        seed = rng.choice(CATEGORIES[category]["seeds"])
        turns = rng.randint(args.min_turns, args.max_turns)
        jobs.append((category, seed, turns))

    written = 0
    failures = 0
    category_counts = {k: 0 for k in CATEGORIES}
    max_failures = args.count * 5
    job_idx = 0

    def attempt_job(category: str, seed: str, turns: int) -> tuple[str, dict[str, Any] | None, str | None]:
        """Return (category, row|None, error|None). Validation errors are returned, not raised."""
        try:
            row = generate_one(
                client=client,
                model=args.model,
                system_prompt=system_prompt,
                category=category,
                seed=seed,
                turns=turns,
                temperature=args.temperature,
                max_retries=args.max_retries,
            )
            # Defense in depth: never let a bad row reach disk even if generate_one changes.
            try:
                validate_conversation(row["messages"])
            except ValueError as exc:
                return category, None, f"validation: {exc}"
            if row.get("chat_template_kwargs") != CHAT_TEMPLATE_KWARGS:
                return category, None, "bad chat_template_kwargs"
            return category, row, None
        except ValueError as exc:
            return category, None, f"validation: {exc}"
        except Exception as exc:  # noqa: BLE001
            return category, None, str(exc)

    def next_job() -> tuple[str, str, int]:
        nonlocal job_idx
        if job_idx >= len(jobs):
            category = pick_category(rng)
            seed = rng.choice(CATEGORIES[category]["seeds"])
            turns = rng.randint(args.min_turns, args.max_turns)
            jobs.append((category, seed, turns))
        job = jobs[job_idx]
        job_idx += 1
        return job

    with args.output.open(file_mode, encoding="utf-8", newline="\n") as out_fh:
        with tqdm(total=args.count, desc="generating") as bar:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                in_flight: dict[Any, tuple[str, str, int]] = {}

                def submit_one() -> None:
                    category, seed, turns = next_job()
                    fut = pool.submit(attempt_job, category, seed, turns)
                    in_flight[fut] = (category, seed, turns)

                # Prime the pipeline.
                for _ in range(min(args.workers, args.count)):
                    submit_one()

                while written < args.count:
                    if failures > max_failures:
                        print(
                            "error: too many failures; aborting (partial file preserved)",
                            file=sys.stderr,
                        )
                        return 1
                    if not in_flight:
                        submit_one()

                    # Wait for any worker to finish, then refill.
                    done_fut = next(as_completed(list(in_flight.keys())))
                    in_flight.pop(done_fut, None)
                    category, row, err = done_fut.result()

                    if row is None:
                        with stats_lock:
                            failures += 1
                        tqdm.write(f"warn: skip/retry row ({err})")
                    else:
                        try:
                            # Re-check validation at write time so a bad row never lands on disk
                            # or crashes the whole run.
                            try:
                                validate_conversation(row["messages"])
                            except ValueError as exc:
                                with stats_lock:
                                    failures += 1
                                tqdm.write(f"warn: skip/retry row (validation: {exc})")
                            else:
                                append_jsonl_row(out_fh, row, lock=write_lock)
                                with stats_lock:
                                    written += 1
                                    category_counts[category] += 1
                                bar.update(1)
                        except Exception as exc:  # noqa: BLE001
                            with stats_lock:
                                failures += 1
                            tqdm.write(f"warn: failed to write row ({exc})")

                    # Keep the pipeline full until we have enough successes queued/written.
                    while (
                        written < args.count
                        and len(in_flight) < args.workers
                        and (written + len(in_flight)) < args.count + max(args.workers, 2)
                    ):
                        # Allow extra in-flight attempts to absorb validation skips.
                        if written >= args.count:
                            break
                        if len(in_flight) >= args.workers:
                            break
                        # Stop submitting once remaining needed successes are already in flight
                        # plus a small skip buffer.
                        needed = args.count - written
                        if len(in_flight) >= needed + args.workers:
                            break
                        submit_one()

                # Cancel leftover work if we already hit the target early.
                for fut in list(in_flight):
                    fut.cancel()

    total = existing_count + written if args.append else written
    print(f"\nWrote {written} new conversations ({total} total) -> {args.output}")
    print("Category mix (this run):")
    for name, n in category_counts.items():
        print(f"  {name}: {n}")
    print(f"Skipped/failed attempts: {failures}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

