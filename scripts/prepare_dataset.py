#!/usr/bin/env python3
"""Clean and split data/raw_aether.jsonl into train_sft + eval_frozen for Aether SFT.

Example:
  py scripts/prepare_dataset.py
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "raw_aether.jsonl"
TRAIN_PATH = ROOT / "data" / "train_sft.jsonl"
EVAL_PATH = ROOT / "data" / "eval_frozen.jsonl"
SYSTEM_PROMPT_PATH = ROOT / "prompts" / "aether_system.txt"

CHAT_TEMPLATE_KWARGS = {"enable_thinking": False}
SHORT_SYSTEM = "You are Aether, an AI assistant developed by Sublayer AI."
SEED = 42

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
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u2014": "-",
        "\u2013": "-",
        "\u00a0": " ",
    }
)

ASSISTANT_FILLER_RE = re.compile(
    r"(?is)^\s*(certainly|sure|of course|great question|absolutely|happy to help)\b[\s,.!:\-]*"
)
VALID_ROLES = {"system", "user", "assistant"}


def sanitize_text(text: str) -> str:
    for bad, good in _MOJIBAKE_REPAIRS:
        text = text.replace(bad, good)
    text = text.replace("\u2026", "...")
    return text.translate(_UNICODE_PUNCT)


def load_full_system_prompt() -> str:
    text = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"empty system prompt: {SYSTEM_PROMPT_PATH}")
    return sanitize_text(text)


def first_user_content(messages: list[dict[str, str]]) -> str | None:
    for msg in messages:
        if msg["role"] == "user":
            return msg["content"].strip()
    return None


def normalize_messages(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("messages must be a non-empty list")
    out: list[dict[str, str]] = []
    for i, msg in enumerate(raw):
        if not isinstance(msg, dict):
            raise ValueError(f"message {i} is not an object")
        role = msg.get("role")
        content = msg.get("content")
        if role not in VALID_ROLES:
            raise ValueError(f"invalid role at {i}: {role!r}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"empty content at {i}")
        out.append({"role": role, "content": sanitize_text(content.strip())})
    return out


def validate_messages(messages: list[dict[str, str]]) -> None:
    if not messages:
        raise ValueError("empty messages")
    if messages[-1]["role"] != "assistant":
        raise ValueError("must end on assistant")

    # Allow optional leading system, then strict user/assistant alternation.
    idx = 0
    if messages[0]["role"] == "system":
        if len(messages) < 3:
            raise ValueError("system conversations need at least system+user+assistant")
        idx = 1
    elif messages[0]["role"] != "user":
        raise ValueError("must start with system or user")

    expected = "user"
    for i in range(idx, len(messages)):
        role = messages[i]["role"]
        if role == "system":
            raise ValueError(f"system role only allowed at index 0 (found at {i})")
        if role != expected:
            raise ValueError(f"role alternation broken at {i}: expected {expected}, got {role}")
        expected = "assistant" if expected == "user" else "user"

    for msg in messages:
        if msg["role"] == "assistant" and ASSISTANT_FILLER_RE.match(msg["content"]):
            raise ValueError("assistant starts with banned filler opener")


def strip_system(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    if messages and messages[0]["role"] == "system":
        return [dict(m) for m in messages[1:]]
    return [dict(m) for m in messages]


def with_system(messages: list[dict[str, str]], system_content: str) -> list[dict[str, str]]:
    body = strip_system(messages)
    return [{"role": "system", "content": sanitize_text(system_content)}, *body]


def make_row(messages: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "messages": messages,
        "chat_template_kwargs": dict(CHAT_TEMPLATE_KWARGS),
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            if "\n" in line:
                raise RuntimeError(f"refusing multi-line JSON for {path}")
            f.write(line + "\n")


def load_raw(path: Path) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = {
        "lines_read": 0,
        "valid": 0,
        "invalid_json": 0,
        "malformed": 0,
        "filler": 0,
        "duplicates": 0,
    }
    rows: list[dict[str, Any]] = []
    seen_first_user: set[str] = set()

    if not path.exists():
        raise SystemExit(f"missing raw dataset: {path}")

    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            stats["lines_read"] += 1
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                stats["invalid_json"] += 1
                continue
            if not isinstance(obj, dict) or "messages" not in obj:
                stats["malformed"] += 1
                continue
            try:
                messages = normalize_messages(obj["messages"])
                validate_messages(messages)
            except ValueError as exc:
                if "filler" in str(exc).lower():
                    stats["filler"] += 1
                else:
                    stats["malformed"] += 1
                continue

            key = first_user_content(messages)
            if key is None:
                stats["malformed"] += 1
                continue
            # Deduplicate identical first user turns.
            dedupe_key = " ".join(key.split()).lower()
            if dedupe_key in seen_first_user:
                stats["duplicates"] += 1
                continue
            seen_first_user.add(dedupe_key)

            rows.append(make_row(messages))
            stats["valid"] += 1

    return rows, stats


def assign_train_system(
    train_rows: list[dict[str, Any]],
    full_system: str,
    rng: random.Random,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    counts = {"full": 0, "short": 0, "none": 0}
    out: list[dict[str, Any]] = []
    for row in train_rows:
        body = strip_system(row["messages"])
        validate_messages(body)  # body alone must still be valid user/assistant
        r = rng.random()
        if r < 0.65:
            messages = with_system(body, full_system)
            counts["full"] += 1
        elif r < 0.80:  # next 15%
            messages = with_system(body, SHORT_SYSTEM)
            counts["short"] += 1
        else:  # remaining 20%
            messages = body
            counts["none"] += 1
        validate_messages(messages)
        out.append(make_row(messages))
    return out, counts


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Prepare Aether SFT train/eval JSONL splits")
    p.add_argument("--input", type=Path, default=RAW_PATH)
    p.add_argument("--train-out", type=Path, default=TRAIN_PATH)
    p.add_argument("--eval-out", type=Path, default=EVAL_PATH)
    p.add_argument("--seed", type=int, default=SEED)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    full_system = load_full_system_prompt()

    rows, stats = load_raw(args.input)
    if not rows:
        print("error: no valid rows after cleaning", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    rng.shuffle(rows)

    n_eval = max(1, int(round(len(rows) * 0.10)))
    if n_eval >= len(rows):
        n_eval = max(1, len(rows) // 10) if len(rows) >= 10 else 1
        n_eval = min(n_eval, len(rows) - 1) if len(rows) > 1 else len(rows)

    eval_raw = rows[:n_eval]
    train_raw = rows[n_eval:]

    # Eval: 100% full system prompt for consistent benchmarking.
    eval_rows = [make_row(with_system(strip_system(r["messages"]), full_system)) for r in eval_raw]
    for r in eval_rows:
        validate_messages(r["messages"])
        assert r["messages"][0]["role"] == "system"
        assert r["messages"][0]["content"] == full_system

    # Train: 65% full / 15% short / 20% none (fresh RNG stream with same seed).
    train_rng = random.Random(args.seed)
    train_rows, sys_counts = assign_train_system(train_raw, full_system, train_rng)

    write_jsonl(args.eval_out, eval_rows)
    write_jsonl(args.train_out, train_rows)

    dropped = stats["invalid_json"] + stats["malformed"] + stats["filler"] + stats["duplicates"]
    print("=== Aether dataset prepare summary ===")
    print(f"input:              {args.input}")
    print(f"lines read:         {stats['lines_read']}")
    print(f"valid loaded:       {stats['valid']}")
    print(f"dropped total:      {dropped}")
    print(f"  invalid JSON:     {stats['invalid_json']}")
    print(f"  malformed:        {stats['malformed']}")
    print(f"  filler openers:   {stats['filler']}")
    print(f"  duplicates:       {stats['duplicates']}")
    print(f"eval_frozen.jsonl:  {len(eval_rows)}  (100% full system)")
    print(f"train_sft.jsonl:    {len(train_rows)}")
    print(f"  full system:      {sys_counts['full']}  (~65%)")
    print(f"  short system:     {sys_counts['short']}  (~15%)")
    print(f"  no system:        {sys_counts['none']}  (~20%)")
    print(f"wrote:              {args.eval_out}")
    print(f"wrote:              {args.train_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
