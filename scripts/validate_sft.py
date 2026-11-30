#!/usr/bin/env python3
"""Quick validation for data/train_sft.jsonl vs eval_frozen.jsonl."""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prepare_dataset import ASSISTANT_FILLER_RE, validate_messages  # noqa: E402
from rebalance_sft import (  # noqa: E402
    OVER_DEFLECT_ASST_RE,
    SUBJECTIVE_USER_RE,
    all_assistant_text,
    first_assistant,
    first_user,
    load_jsonl,
    normalize_key,
)

TRAIN = ROOT / "data" / "train_sft.jsonl"
EVAL = ROOT / "data" / "eval_frozen.jsonl"


def main() -> int:
    train = load_jsonl(TRAIN)
    eval_rows = load_jsonl(EVAL)
    eval_keys = {normalize_key(first_user(r["messages"])) for r in eval_rows}
    errors: list[str] = []

    lengths: list[int] = []
    over_deflect = 0
    seen: set[str] = set()

    for i, row in enumerate(train):
        try:
            if set(row.keys()) < {"messages", "chat_template_kwargs"}:
                raise ValueError(f"unexpected keys {sorted(row.keys())}")
            validate_messages(row["messages"])
            if row.get("chat_template_kwargs") != {"enable_thinking": False}:
                raise ValueError("bad chat_template_kwargs")
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            if "\n" in line:
                raise ValueError("newline in serialized row")
            for m in row["messages"]:
                if m["role"] == "assistant" and ASSISTANT_FILLER_RE.match(m["content"]):
                    raise ValueError("banned filler opener")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"row {i}: {exc}")
            continue

        u = first_user(row["messages"])
        a = first_assistant(row["messages"])
        key = normalize_key(u)
        if key in seen:
            errors.append(f"row {i}: duplicate first-user key")
        seen.add(key)
        if key in eval_keys:
            errors.append(f"row {i}: eval leakage on first-user")

        lengths.append(len(all_assistant_text(row["messages"]).split()))
        if SUBJECTIVE_USER_RE.search(u) and OVER_DEFLECT_ASST_RE.search(a[:220]):
            over_deflect += 1

    print("=== validate_sft ===")
    print(f"rows:                    {len(train)}")
    print(f"avg assistant words:     {statistics.mean(lengths):.1f}" if lengths else "n/a")
    print(f"median assistant words:  {statistics.median(lengths)}" if lengths else "n/a")
    if lengths:
        s = sorted(lengths)
        p10 = s[max(0, int(0.1 * len(s)) - 1)]
        p90 = s[min(len(s) - 1, int(0.9 * len(s)))]
        print(f"p10 / p90 words:         {p10} / {p90}")
    print(f"eval_frozen rows:        {len(eval_rows)}")
    print(f"first-user eval overlap: {sum(1 for k in seen if k in eval_keys)}")
    print(f"subjective over-deflect: {over_deflect}")
    print(f"jsonl valid:             {not errors}")
    if errors:
        print("ERRORS:")
        for e in errors[:20]:
            print(" ", e)
        if len(errors) > 20:
            print(f"  ... +{len(errors) - 20} more")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
