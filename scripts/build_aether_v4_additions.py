#!/usr/bin/env python3
"""Assemble data/aether_v4_additions.jsonl from v4_jobs_data + hand-authored responses."""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prepare_dataset import ASSISTANT_FILLER_RE, sanitize_text, validate_messages  # noqa: E402
from rebalance_sft import first_assistant, first_user, load_jsonl, normalize_key  # noqa: E402
from v4_jobs_data import JOBS  # noqa: E402
from aether_v4_responses import RESPONSES  # noqa: E402

OUT = ROOT / "data" / "aether_v4_additions.jsonl"
CHAT_KW = {"enable_thinking": False}

LEAKAGE_RE = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:1\.\s*)?INVESTIGATE\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:2\.\s*)?UNDERSTAND\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:3\.\s*)?STRATEGIZE\b"
    r"|^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:4\.\s*)?EXECUTE\b"
)
BANNED_OPENER_RE = re.compile(r"(?is)^\s*(here are|summary:|the key takeaway is|let'?s dive in)")


def build_row(kind: str, users: list[str]) -> dict:
    if kind == "multi":
        a1, a2 = RESPONSES[users[0]]
        messages = [
            {"role": "user", "content": users[0]},
            {"role": "assistant", "content": a1},
            {"role": "user", "content": users[1]},
            {"role": "assistant", "content": a2},
        ]
    else:
        messages = [
            {"role": "user", "content": users[0]},
            {"role": "assistant", "content": RESPONSES[users[0]]},
        ]
    validate_messages(messages)
    for m in messages:
        if m["role"] != "assistant":
            continue
        c = m["content"]
        if LEAKAGE_RE.search(c):
            raise ValueError(f"leakage: {users[0][:40]}")
        if ASSISTANT_FILLER_RE.match(c):
            raise ValueError(f"filler: {users[0][:40]}")
        if BANNED_OPENER_RE.match(c):
            raise ValueError(f"opener: {users[0][:40]}")
    return {"messages": [{"role": m["role"], "content": sanitize_text(m["content"])} for m in messages], "chat_template_kwargs": dict(CHAT_KW)}


def main() -> int:
    eval_keys = {normalize_key(first_user(r["messages"])) for r in load_jsonl(ROOT / "data" / "eval_frozen.jsonl")}
    train_keys = {normalize_key(first_user(r["messages"])) for r in load_jsonl(ROOT / "data" / "train_sft.jsonl")}
    forbidden = eval_keys | train_keys
    lines: list[str] = []
    seen: set[str] = set()
    first_wc: list[int] = []
    missing: list[str] = []

    for kind, users in JOBS:
        key = normalize_key(users[0])
        if key in forbidden:
            raise SystemExit(f"overlap eval/train: {users[0]}")
        if users[0] not in RESPONSES:
            missing.append(users[0])
            continue
        if key in seen:
            raise SystemExit(f"duplicate: {users[0]}")
        seen.add(key)
        row = build_row(kind, users)
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        if "\n" in line:
            raise SystemExit("newline in row")
        lines.append(line)
        first_wc.append(len(first_assistant(row["messages"]).split()))

    if missing:
        print(f"missing {len(missing)} responses", file=sys.stderr)
        for m in missing[:5]:
            print(m, file=sys.stderr)
        return 1

    if len(lines) != 150:
        raise SystemExit(f"expected 150 rows, got {len(lines)}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    med = statistics.median(first_wc)
    print(f"path={OUT}")
    print(f"lines={len(lines)}")
    print(f"median_first_assistant_words={med}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())