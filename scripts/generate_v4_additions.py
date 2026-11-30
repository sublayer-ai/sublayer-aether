#!/usr/bin/env python3
"""Generate data/aether_v4_additions.jsonl from fixed v4_jobs_data JOBS via Ollama."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI
from tqdm import tqdm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from generate_seed_data import (  # noqa: E402
    create_completion,
    extract_json_object,
    has_leakage,
    message_text,
    sanitize_text,
    strip_think_and_fences,
)
from prepare_dataset import ASSISTANT_FILLER_RE, validate_messages  # noqa: E402
from rebalance_sft import first_assistant, first_user, load_jsonl, normalize_key  # noqa: E402
from v4_jobs_data import JOBS  # noqa: E402

OUT = ROOT / "data" / "aether_v4_additions.jsonl"
EVAL = ROOT / "data" / "eval_frozen.jsonl"
TRAIN = ROOT / "data" / "train_sft.jsonl"
SYSTEM_PATH = ROOT / "deploy" / "aether_system_prompt.txt"
CHAT_KW = {"enable_thinking": False}

BANNED_OPENERS = re.compile(
    r"(?is)^\s*(here are|here'?s why|summary:|the key takeaway is|let'?s dive in|in conclusion:)"
)
SHORT_WC = (45, 130)
LONG_WC = (280, 490)
FOLLOW_WC = (35, 140)


def load_system() -> str:
    return sanitize_text(SYSTEM_PATH.read_text(encoding="utf-8").strip())


def build_instruction(kind: str, users: list[str]) -> str:
    turns = len(users)
    user_block = "\n".join(f'{i + 1}. "{u}"' for i, u in enumerate(users))
    if kind == "long":
        style = (
            "First (only) assistant turn: multi-option comparison/breakdown, 300-450 words, "
            "use ### headers and/or `- **Lead:**` bullets with 2-3 concrete sentences each."
        )
    elif kind == "short":
        style = "Single assistant turn: 50-120 words, 2-4 crisp sentences."
    else:
        style = (
            "Two assistant turns: first turn 300-450 words with scannable structure; "
            "second turn 50-120 words, commits harder with a clear pick or next action."
        )
    return f"""Generate Aether SFT JSON for these EXACT user messages (verbatim, do not rephrase):
{user_block}

{style}

Voice (match Sublayer Aether):
- Direct, candid, understated. No corporate filler ("Certainly", "Great question", "Here are...", "Summary:").
- No INVESTIGATE/UNDERSTAND/STRATEGIZE/EXECUTE labels. No tool-use fiction.
- ASCII punctuation only (hyphen, not em-dash). No markdown JSON fences.

Return ONLY a JSON object:
{{"messages":[{{"role":"user","content":"..."}},{{"role":"assistant","content":"..."}}, ...]}}

Rules:
- Exactly {turns} user turns and {turns} assistant turns, alternating, end on assistant.
- No system message in JSON.
- User contents must match the numbered strings exactly.
- Do not add extra user turns.
"""


def normalize_dialogue(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        raise ValueError("messages not a list")
    out: list[dict[str, str]] = []
    for i, msg in enumerate(raw):
        if not isinstance(msg, dict):
            raise ValueError(f"message {i} invalid")
        role = msg.get("role")
        content = msg.get("content")
        if role not in {"user", "assistant"}:
            raise ValueError(f"bad role {role}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("empty content")
        out.append({"role": role, "content": sanitize_text(content.strip())})
    return out


def wc_range_for(content: str, kind: str, index: int, job_kind: str) -> tuple[int, int]:
    if job_kind == "multi" and index == 1:
        return FOLLOW_WC
    if job_kind == "short":
        return SHORT_WC
    return LONG_WC


def validate_row(job_kind: str, users: list[str], messages: list[dict[str, str]], forbidden: set[str]) -> None:
    validate_messages(messages)
    got_users = [m["content"] for m in messages if m["role"] == "user"]
    if got_users != users:
        raise ValueError("user text mismatch")
    key = normalize_key(users[0])
    if key in forbidden:
        raise ValueError("forbidden first-user key overlap")
    for i, m in enumerate(m for m in messages if m["role"] == "assistant"):
        c = m["content"]
        if has_leakage(c):
            raise ValueError("stage leakage")
        if ASSISTANT_FILLER_RE.match(c):
            raise ValueError("banned filler")
        if BANNED_OPENERS.match(c):
            raise ValueError("banned opener")
        lo, hi = wc_range_for(c, job_kind, i, job_kind)
        n = len(c.split())
        if not (lo <= n <= hi):
            raise ValueError(f"assistant[{i}] word count {n}, want {lo}-{hi}")


def generate_one(
    client: OpenAI,
    *,
    model: str,
    system: str,
    kind: str,
    users: list[str],
    temperature: float,
    max_retries: int,
    forbidden: set[str],
) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            completion = create_completion(
                client,
                model=model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": build_instruction(kind, users)},
                ],
            )
            raw = message_text(completion.choices[0].message)
            raw = strip_think_and_fences(raw)
            payload = extract_json_object(raw)
            messages = normalize_dialogue(payload.get("messages"))
            validate_row(kind, users, messages, forbidden)
            return {"messages": messages, "chat_template_kwargs": dict(CHAT_KW)}
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(min(2 ** (attempt - 1), 8))
    raise RuntimeError(last_err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.getenv("AETHER_TEACHER_MODEL", "qwen3.5:9b"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.85)
    ap.add_argument("--max-retries", type=int, default=5)
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()

    system = load_system()
    client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "http://localhost:11434/v1"), api_key=os.getenv("OPENAI_API_KEY", "ollama"))
    eval_keys = {normalize_key(first_user(r["messages"])) for r in load_jsonl(EVAL)}
    train_keys = {normalize_key(first_user(r["messages"])) for r in load_jsonl(TRAIN)}
    forbidden = set(eval_keys) | set(train_keys)

    for kind, users in JOBS:
        k = normalize_key(users[0])
        if k in forbidden:
            raise SystemExit(f"job overlaps eval/train: {users[0][:80]}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any] | None] = [None] * len(JOBS)
    lock = threading.Lock()
    failures: list[str] = []

    def run(i: int) -> None:
        kind, users = JOBS[i]
        try:
            row = generate_one(
                client,
                model=args.model,
                system=system,
                kind=kind,
                users=users,
                temperature=args.temperature,
                max_retries=args.max_retries,
                forbidden=forbidden,
            )
            with lock:
                rows[i] = row
                forbidden.add(normalize_key(users[0]))
        except Exception as exc:  # noqa: BLE001
            with lock:
                failures.append(f"job {i} ({kind}): {exc}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(run, i) for i in range(len(JOBS))]
        for _ in tqdm(as_completed(futs), total=len(futs), desc="v4 additions"):
            pass

    if failures:
        for f in failures[:20]:
            print(f"FAIL: {f}", file=sys.stderr)
        print(f"{len(failures)} failures", file=sys.stderr)
        return 1

    seen: set[str] = set()
    lines: list[str] = []
    first_wcs: list[int] = []
    for i, row in enumerate(rows):
        assert row is not None
        key = normalize_key(first_user(row["messages"]))
        if key in seen:
            raise SystemExit(f"duplicate key at {i}")
        seen.add(key)
        validate_messages(row["messages"])
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        if "\n" in line:
            raise SystemExit("newline in row")
        lines.append(line)
        first_wcs.append(len(first_assistant(row["messages"]).split()))

    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    med = sorted(first_wcs)[len(first_wcs) // 2]
    print(f"wrote {args.output} rows={len(lines)} median_first_assistant_words={med}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())