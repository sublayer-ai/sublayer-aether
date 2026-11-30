#!/usr/bin/env python3
"""Audit v3 SFT data, merge v4 additions, write train/eval JSONL (95/5).

Example:
  py scripts/build_v4_dataset.py
  py scripts/build_v4_dataset.py --v3 data/train_sft.jsonl --additions data/aether_v4_additions.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prepare_dataset import (  # noqa: E402
    ASSISTANT_FILLER_RE,
    CHAT_TEMPLATE_KWARGS,
    SHORT_SYSTEM,
    assign_train_system,
    first_user_content,
    load_full_system_prompt,
    make_row,
    normalize_messages,
    sanitize_text,
    validate_messages,
    with_system,
    write_jsonl,
)

DEFAULT_V3 = ROOT / "data" / "train_sft.jsonl"
DEFAULT_ADDITIONS = ROOT / "data" / "aether_v4_additions.jsonl"
DEFAULT_EVAL_FROZEN = ROOT / "data" / "eval_frozen.jsonl"
DEFAULT_TRAIN_OUT = ROOT / "data" / "aether_v4_train.jsonl"
DEFAULT_EVAL_OUT = ROOT / "data" / "aether_v4_eval.jsonl"
DEPLOY_SYSTEM = ROOT / "deploy" / "aether_system_prompt.txt"

TOOL_PHRASE_RE = re.compile(
    r"(?is)("
    r"\bNo tool needed\b|"
    r"<tool_call\b|</tool_call>|"
    r"<function(?:_call|_response)?\b|"
    r"\bI(?:'ll| will) (?:now )?(?:browse|search the web|call the tool)\b"
    r")"
)
CHATML_BLEED_RE = re.compile(r"<\|im_(?:start|end)\|>|<think>|</think>", re.I)
STAGE_RE = re.compile(
    r"(?m)^\s*(?:1\.\s*)?INVESTIGATE\b|^\s*(?:2\.\s*)?UNDERSTAND\b|"
    r"^\s*(?:3\.\s*)?STRATEGIZE\b|^\s*(?:4\.\s*)?EXECUTE\b"
)
FILLER_OPEN_RE = re.compile(
    r"(?is)^\s*(Here are|Here's a summary|Summary:|The key takeaway is|"
    r"Certainly!?|Sure!?|Great question)\b"
)
MULTI_USER_RE = re.compile(
    r"(?is)\b(rank|top\s+\d|compare|versus|\bvs\.?\b|tradeoff|which (?:should|fit)|"
    r"recommend|best (?:way|option|tool|stack)|break down|breakdown)\b"
)


def load_system_prompt() -> str:
    path = DEPLOY_SYSTEM if DEPLOY_SYSTEM.exists() else ROOT / "prompts" / "aether_system.txt"
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"empty system prompt: {path}")
    return sanitize_text(text)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"missing file: {path}")
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSON ({exc})") from exc
            rows.append(obj)
    return rows


def normalize_key(text: str) -> str:
    return " ".join(sanitize_text(text).lower().split())


def first_assistant(messages: list[dict[str, str]]) -> str:
    for msg in messages:
        if msg["role"] == "assistant":
            return msg["content"]
    return ""


def all_assistant_text(messages: list[dict[str, str]]) -> str:
    return "\n".join(m["content"] for m in messages if m["role"] == "assistant")


def row_issues(messages: list[dict[str, str]]) -> list[str]:
    flags: list[str] = []
    if not any(m["role"] == "assistant" for m in messages):
        return ["missing_assistant"]
    if messages[-1]["role"] != "assistant":
        flags.append("ends_on_user")

    user = first_user_content(messages) or ""
    multi = bool(MULTI_USER_RE.search(user))

    for msg in messages:
        if msg["role"] != "assistant":
            continue
        content = msg["content"]
        words = len(content.split())
        if not content.strip():
            flags.append("empty_assistant")
        if TOOL_PHRASE_RE.search(content):
            flags.append("tool_phrase")
        if CHATML_BLEED_RE.search(content):
            flags.append("chatml_bleed")
        if STAGE_RE.search(content):
            flags.append("stage_headers")
        if FILLER_OPEN_RE.search(content) or ASSISTANT_FILLER_RE.match(content):
            flags.append("filler_open")
        if words <= 8:
            flags.append("shallow_oneline")

    first_asst = first_assistant(messages)
    if multi and first_asst:
        w0 = len(first_asst.split())
        if w0 < 40 and first_asst.count("\n") < 2:
            flags.append("multi_too_shallow")
    return flags


def audit_and_clean(
    raw_rows: list[dict[str, Any]],
    *,
    drop_flags: set[str],
) -> tuple[list[dict[str, Any]], Counter[str], list[str]]:
    stats: Counter[str] = Counter()
    cleaned: list[dict[str, Any]] = []
    notes: list[str] = []

    for i, raw in enumerate(raw_rows):
        stats["input"] += 1
        try:
            messages = normalize_messages(raw.get("messages"))
            validate_messages(messages)
        except Exception as exc:  # noqa: BLE001
            stats["malformed"] += 1
            notes.append(f"v3[{i}]: malformed ({exc})")
            continue

        flags = row_issues(messages)
        for flag in flags:
            stats[f"flag_{flag}"] += 1
        if any(f in drop_flags for f in flags):
            stats["dropped"] += 1
            notes.append(f"v3[{i}]: dropped ({', '.join(flags)})")
            continue

        # Light fix: strip banned filler openers if somehow present past validate.
        fixed: list[dict[str, str]] = []
        for msg in messages:
            content = msg["content"]
            if msg["role"] == "assistant":
                content = FILLER_OPEN_RE.sub("", content).lstrip()
                content = sanitize_text(content)
            fixed.append({"role": msg["role"], "content": content})
        try:
            validate_messages(fixed)
        except Exception as exc:  # noqa: BLE001
            stats["dropped"] += 1
            notes.append(f"v3[{i}]: dropped after fix ({exc})")
            continue

        row = dict(raw)
        row["messages"] = fixed
        row["chat_template_kwargs"] = dict(CHAT_TEMPLATE_KWARGS)
        cleaned.append(row)
        stats["kept"] += 1

    return cleaned, stats, notes


def ingest_additions(
    path: Path,
    *,
    full_system: str,
    rng: random.Random,
    blocked_keys: set[str],
) -> tuple[list[dict[str, Any]], Counter[str]]:
    stats: Counter[str] = Counter()
    rows_out: list[dict[str, Any]] = []
    raw_rows = load_jsonl(path)
    stats["input"] = len(raw_rows)

    prepared: list[dict[str, Any]] = []
    for i, raw in enumerate(raw_rows):
        try:
            messages = normalize_messages(raw.get("messages"))
            # Allow addition rows without system; strip if present then re-mix later.
            if messages and messages[0]["role"] == "system":
                messages = messages[1:]
            validate_messages(messages)
        except Exception as exc:  # noqa: BLE001
            stats["malformed"] += 1
            print(f"addition[{i}] malformed: {exc}", file=sys.stderr)
            continue

        flags = row_issues(messages)
        if any(
            f in flags
            for f in (
                "tool_phrase",
                "chatml_bleed",
                "stage_headers",
                "filler_open",
                "missing_assistant",
                "ends_on_user",
                "empty_assistant",
            )
        ):
            stats["dropped_bad"] += 1
            continue

        key = normalize_key(first_user_content(messages) or "")
        if not key or key in blocked_keys:
            stats["overlap_or_empty"] += 1
            continue
        blocked_keys.add(key)
        prepared.append(make_row(messages))
        stats["accepted"] += 1

    mixed, mix_counts = assign_train_system(prepared, full_system, rng)
    stats.update({f"sys_{k}": v for k, v in mix_counts.items()})
    rows_out.extend(mixed)
    return rows_out, stats


def dedupe_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dupes = 0
    for row in rows:
        key = normalize_key(first_user_content(row["messages"]) or "")
        if not key or key in seen:
            dupes += 1
            continue
        seen.add(key)
        out.append(row)
    return out, dupes


def split_train_eval(
    rows: list[dict[str, Any]],
    *,
    eval_ratio: float,
    seed: int,
    frozen_eval_keys: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = random.Random(seed)
    # Prefer moving non-frozen-overlapping rows into eval.
    candidates = [
        r
        for r in rows
        if normalize_key(first_user_content(r["messages"]) or "") not in frozen_eval_keys
    ]
    rng.shuffle(candidates)
    n_eval = max(1, int(round(len(rows) * eval_ratio))) if rows else 0
    n_eval = min(n_eval, len(candidates))
    eval_keys = {
        normalize_key(first_user_content(r["messages"]) or "") for r in candidates[:n_eval]
    }
    train: list[dict[str, Any]] = []
    eval_rows: list[dict[str, Any]] = []
    for row in rows:
        key = normalize_key(first_user_content(row["messages"]) or "")
        if key in eval_keys:
            eval_rows.append(row)
        else:
            train.append(row)
    return train, eval_rows


def summarize(rows: list[dict[str, Any]], label: str) -> None:
    lengths = [len(all_assistant_text(r["messages"]).split()) for r in rows]
    first_lens = [len(first_assistant(r["messages"]).split()) for r in rows]
    print(f"=== {label} ===")
    print(f"rows:                 {len(rows)}")
    if lengths:
        print(f"asst words mean:      {statistics.mean(lengths):.1f}")
        print(f"asst words median:    {statistics.median(lengths)}")
        s = sorted(lengths)
        print(f"asst words p10/p90:   {s[int(0.1 * (len(s) - 1))]} / {s[int(0.9 * (len(s) - 1))]}")
        print(f"first-asst median:    {statistics.median(first_lens)}")


def main() -> int:
    p = argparse.ArgumentParser(description="Build Aether v4 train/eval JSONL")
    p.add_argument("--v3", type=Path, default=DEFAULT_V3, help="Existing v3 train JSONL")
    p.add_argument(
        "--additions",
        type=Path,
        default=DEFAULT_ADDITIONS,
        help="New high-signal additions JSONL (~150)",
    )
    p.add_argument("--frozen-eval", type=Path, default=DEFAULT_EVAL_FROZEN)
    p.add_argument("--train-out", type=Path, default=DEFAULT_TRAIN_OUT)
    p.add_argument("--eval-out", type=Path, default=DEFAULT_EVAL_OUT)
    p.add_argument("--eval-ratio", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--keep-shallow",
        action="store_true",
        help="Do not drop shallow one-line assistants from v3",
    )
    args = p.parse_args()

    full_system = load_system_prompt()
    rng = random.Random(args.seed)

    drop_flags = {
        "tool_phrase",
        "chatml_bleed",
        "stage_headers",
        "filler_open",
        "missing_assistant",
        "ends_on_user",
        "empty_assistant",
        "multi_too_shallow",
    }
    if not args.keep_shallow:
        drop_flags.add("shallow_oneline")

    print(f"system prompt: {DEPLOY_SYSTEM if DEPLOY_SYSTEM.exists() else 'prompts/aether_system.txt'}")
    print(f"scanning v3:   {args.v3}")
    v3_raw = load_jsonl(args.v3)
    cleaned, audit_stats, notes = audit_and_clean(v3_raw, drop_flags=drop_flags)
    print(
        "v3 audit: "
        f"input={audit_stats['input']} kept={audit_stats['kept']} "
        f"dropped={audit_stats['dropped']} malformed={audit_stats['malformed']}"
    )
    for key, val in sorted(audit_stats.items()):
        if key.startswith("flag_") and val:
            print(f"  {key}: {val}")
    for note in notes[:12]:
        print(f"  note: {note}")
    if len(notes) > 12:
        print(f"  note: ... +{len(notes) - 12} more")

    frozen = load_jsonl(args.frozen_eval) if args.frozen_eval.exists() else []
    frozen_keys = {
        normalize_key(first_user_content(normalize_messages(r["messages"])) or "")
        for r in frozen
        if isinstance(r.get("messages"), list)
    }

    blocked = {
        normalize_key(first_user_content(r["messages"]) or "") for r in cleaned
    } | frozen_keys

    # Re-stamp cleaned v3 with deploy system mix for consistency.
    body_only = []
    for row in cleaned:
        msgs = row["messages"]
        if msgs and msgs[0]["role"] == "system":
            msgs = msgs[1:]
        body_only.append(make_row(msgs))
    cleaned_mixed, _ = assign_train_system(body_only, full_system, random.Random(args.seed + 1))

    print(f"loading additions: {args.additions}")
    additions, add_stats = ingest_additions(
        args.additions,
        full_system=full_system,
        rng=random.Random(args.seed + 2),
        blocked_keys=set(blocked),
    )
    print(
        "additions: "
        f"input={add_stats['input']} accepted={add_stats['accepted']} "
        f"dropped_bad={add_stats['dropped_bad']} overlap={add_stats['overlap_or_empty']} "
        f"malformed={add_stats['malformed']}"
    )

    merged = cleaned_mixed + additions
    merged, n_dupes = dedupe_rows(merged)
    print(f"merged dedupe removed: {n_dupes}; pool={len(merged)}")

    train_rows, eval_rows = split_train_eval(
        merged,
        eval_ratio=args.eval_ratio,
        seed=args.seed + 3,
        frozen_eval_keys=frozen_keys,
    )

    # Ensure eval has chat_template_kwargs and no leakage into train.
    eval_keys = {normalize_key(first_user_content(r["messages"]) or "") for r in eval_rows}
    train_rows = [
        r
        for r in train_rows
        if normalize_key(first_user_content(r["messages"]) or "") not in eval_keys
    ]
    for bucket in (train_rows, eval_rows):
        for row in bucket:
            row["chat_template_kwargs"] = dict(CHAT_TEMPLATE_KWARGS)

    write_jsonl(args.train_out, train_rows)
    write_jsonl(args.eval_out, eval_rows)

    summarize(train_rows, "aether_v4_train")
    summarize(eval_rows, "aether_v4_eval")
    leak = sum(
        1
        for r in train_rows
        if normalize_key(first_user_content(r["messages"]) or "") in frozen_keys
    )
    print(f"frozen-eval leakage into train: {leak}")
    print(f"wrote: {args.train_out}")
    print(f"wrote: {args.eval_out}")
    return 0 if leak == 0 and train_rows and eval_rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
