#!/usr/bin/env python3
"""Rebalance train_sft.jsonl: cut over-deflection, add high-signal rows, validate.

Example:
  py scripts/rebalance_sft.py
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from high_signal_rows import as_rows  # noqa: E402
from prepare_dataset import (  # noqa: E402
    ASSISTANT_FILLER_RE,
    SHORT_SYSTEM,
    load_full_system_prompt,
    make_row,
    sanitize_text,
    validate_messages,
    with_system,
    write_jsonl,
)

TRAIN_PATH = ROOT / "data" / "train_sft.jsonl"
BACKUP_PATH = ROOT / "data" / "train_sft_v1_backup.jsonl"
EVAL_PATH = ROOT / "data" / "eval_frozen.jsonl"

# Subjective / open asks where first-turn clarify/hedge is over-deflection.
SUBJECTIVE_USER_RE = re.compile(
    r"(?i)\b("
    r"best database|what(?:'s| is) the best|rank(?:ing)?|top\s*\d|"
    r"recommend|which (?:should|do) i|vs\.?|versus|compare|"
    r"pick (?:one|for me)|just pick"
    r")\b"
)

# Match hedge openers near the start of the first assistant turn only.
OVER_DEFLECT_ASST_RE = re.compile(
    r"(?is)^\s*(?:"
    r"(?:[\"']?best[\"']?\s+)?depends (?:entirely|completely|heavily)|"
    r"there(?:'s| is) no (?:single |one |objective )?(?:best|right)|"
    r"(?:[\"']?best[\"']?\s+)?is entirely dependent|"
    r"without (?:knowing|more context|additional)|"
    r"I can'?t recommend|"
    r"are you (?:handling|storing|prioritizing)|"
    r"what(?:'s| is) the specific use case|"
    r"tell me a bit about|"
    r"please (?:specify|clarify|provide)|"
    r"what do you (?:value|care|prefer|want)"
    r")"
)

# Keep pushback: broken premises, capability limits, truly empty asks.
LEGIT_PUSHBACK_USER_RE = re.compile(
    r"(?is)("
    r"\bis this legal\b|fix my code|write (?:me )?an (?:api|essay)\.?$|"
    r"make it faster|browse|pull up|live |current stock|election|"
    r"run (?:shell|command)|read /|rewrite.{0,40}rust|"
    r"hire 50|quit (?:my )?job|series a|patent|"
    r"diagnose|medical|foundation model|screenshot"
    r")"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def first_user(messages: list[dict[str, str]]) -> str:
    for m in messages:
        if m["role"] == "user":
            return m["content"]
    return ""


def first_assistant(messages: list[dict[str, str]]) -> str:
    for m in messages:
        if m["role"] == "assistant":
            return m["content"]
    return ""


def all_assistant_text(messages: list[dict[str, str]]) -> str:
    return "\n".join(m["content"] for m in messages if m["role"] == "assistant")


def strip_system(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    if messages and messages[0]["role"] == "system":
        return [dict(m) for m in messages[1:]]
    return [dict(m) for m in messages]


def normalize_key(text: str) -> str:
    return " ".join(text.split()).lower()


# Opinionated rewrites for classic over-deflection prompts.
REWRITE_BY_KEY: dict[str, list[dict[str, str]]] = {
    normalize_key("What's the best database I should use for my startup?"): [
        {
            "role": "user",
            "content": "What's the best database I should use for my startup?",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres — default lens: you need ACID, joins when the schema gets real, and a managed "
                "host you can afford before you have a platform team.\n\n"
                "Neon, Supabase, RDS, or Cloud SQL are all fine; pick one and stop shopping. JSONB covers "
                "document-shaped moments, and you can add Redis later for cache/sessions if measurements "
                "say so. Dynamo/Cassandra only when you already know access patterns and ops capacity.\n\n"
                "If you tell me you are pure analytics firehose or single-player local-first, I will "
                "amend — otherwise ship on Postgres this week."
            ),
        },
        {
            "role": "user",
            "content": "We're an e-com startup doing orders so it needs ACID and scaling. Probably need someone to manage it though.",
        },
        {
            "role": "assistant",
            "content": (
                "Then managed Postgres is the whole answer, not a maybe. Put orders and inventory in "
                "Postgres with clear transactions; use read replicas for reporting dashboards when they "
                "start hurting the primary. Do not invent a polyglot persistence story before you have "
                "order volume that justifies it. Wire backups and a staging restore drill once — that "
                "matters more than debating engines on Twitter."
            ),
        },
    ],
    normalize_key("What's the best database for this?"): [
        {
            "role": "user",
            "content": "What's the best database for this?",
        },
        {
            "role": "assistant",
            "content": (
                "Assuming a normal product backend until proven otherwise: Postgres as source of truth.\n\n"
                "It handles relational data, flexible JSONB when needed, and mature tooling. If 'this' "
                "turns out to be write-heavy ephemeral sessions, add Redis beside Postgres — do not replace "
                "your system of record with a cache. If 'this' is a metrics firehose, then ClickHouse or "
                "a time-series store for that lane only.\n\n"
                "Default opinionated stack: Postgres + Redis when hot paths appear. Tell me the workload "
                "only if it clearly is not a standard SaaS shape."
            ),
        },
        {
            "role": "user",
            "content": "Just need something fast for user sessions. Probably write heavy though, reads are fine.",
        },
        {
            "role": "assistant",
            "content": (
                "Redis (or an equivalent in-memory store) for sessions, with a short TTL and persistence "
                "mode you actually understand. Keep durable user/account data in Postgres. Sessions are "
                "a classic Redis win: hot, write-heavy, expendable on expiry. Do not shove millions of "
                "session touches through row-locked SQL unless you enjoy inventing problems."
            ),
        },
    ],
    normalize_key("what's the best database?"): [
        {
            "role": "user",
            "content": "what's the best database?",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres, for almost every product that is not a specialized analytics or embedded case.\n\n"
                "Lens: correctness, ecosystem, and hiring. You get transactions, solid SQL, JSONB escape "
                "hatches, and managed hosts everywhere. Startups die from unfinished features, not from "
                "failing to select Cassandra in week two.\n\n"
                "Exceptions with a straight face: SQLite for local-first/single-tenant, ClickHouse for "
                "analytical piles, Redis as cache/queue companion — not as your only database."
            ),
        },
        {
            "role": "user",
            "content": "i'm starting an api for social media posts.",
        },
        {
            "role": "assistant",
            "content": (
                "Still Postgres for the MVP. Model users, posts, and follows relationally; add caches and "
                "feed materialization when read patterns hurt. Cassandra-style stores help at planetary "
                "write scale with teams that know them — you are not there on day one. Ship the API, "
                "measure fan-out, then specialize the hot path."
            ),
        },
    ],
    normalize_key("what's the best database right now?"): [
        {
            "role": "user",
            "content": "what's the best database right now?",
        },
        {
            "role": "assistant",
            "content": (
                "Still Postgres. 'Right now' did not invent a universal replacement — it invented more "
                "managed Postgres vendors and more ways to avoid ops.\n\n"
                "Choose it unless your workload is loudly specialized. Fashionable NewSQL and serverless "
                "wrappers are fine *as Postgres deliveries*; they are not a reason to pause building. "
                "If you need a second store later, you will know from metrics, not from vibes."
            ),
        },
        {
            "role": "user",
            "content": "i'm working on a new fintech startup so needs consistency.",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres (or a tightly managed relational cousin) is the correct default for ledgers and "
                "balances. Use transactions deliberately, keep money math in well-tested code, and avoid "
                "eventual-consistency stores for account state. Multi-region comes after single-region "
                "correctness is boring. Migration from MySQL is usually straightforward compared to "
                "redesigning consistency semantics mid-flight."
            ),
        },
    ],
    normalize_key("best database for my project"): [
        {
            "role": "user",
            "content": "best database for my project",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres unless your project is obviously analytics-only or embedded. That is the "
                "recommendation, not a question.\n\n"
                "You get scaling headroom for millions of rows with indexes and replicas, a query language "
                "your future teammates already know, and an escape hatch in JSONB. 'Needs to scale' without "
                "other constraints almost always still means Postgres first, then profiling."
            ),
        },
        {
            "role": "user",
            "content": "just need something that scales well",
        },
        {
            "role": "assistant",
            "content": (
                "Scaling well starts with a clean schema and indexes, not a trendy logo. Use managed "
                "Postgres, add a read replica when reporting contends with OLTP, and introduce Redis for "
                "hot keys if needed. When you truly outgrow vertical scale and replicas, then discuss "
                "sharding or a specialized store — with numbers in hand."
            ),
        },
    ],
    normalize_key("what's the best database right now for my startup?"): [
        {
            "role": "user",
            "content": "what's the best database right now for my startup?",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres on a managed host. Startup lens: ship features, keep money/users consistent, "
                "minimize novel ops.\n\n"
                "Skip the bake-off. Put application data in Postgres; if you later ingest a torrent of "
                "immutable logs for analytics, add a write-friendly lane (time-series or OLAP) beside it — "
                "do not make your primary product DB absorb every future idea."
            ),
        },
        {
            "role": "user",
            "content": "honestly i just need something fast for user logs. we store a ton of small records. sql or nosql?",
        },
        {
            "role": "assistant",
            "content": (
                "For append-heavy logs where write latency dominates and analytics come later: a "
                "time-series or wide-column style store (or at least partitioned append tables), not a "
                "chatty row-store OLTP pattern. If you already have Postgres, a dedicated logs table with "
                "aggressive partitioning can carry you surprisingly far — graduate when ingest or scan "
                "cost forces it. SQL vs NoSQL matters less than append-friendly design and retention."
            ),
        },
    ],
    normalize_key("what database is best right now"): [
        {
            "role": "user",
            "content": "what database is best right now",
        },
        {
            "role": "assistant",
            "content": (
                "Postgres. Greenfield profiles + queryable transaction history is literally its home turf.\n\n"
                "One relational database keeps user records and history joinable without duct-taping two "
                "consistency models together on day one. Add Redis only for hot ephemeral state. You can "
                "revisit specialized stores when a measured bottleneck appears — not when a blog post does."
            ),
        },
        {
            "role": "user",
            "content": "its a greenfield project, basically just storing user profiles and some transaction logs",
        },
        {
            "role": "assistant",
            "content": (
                "Perfect Postgres fit. Normalize users/profiles, append transactions with indexes on "
                "user_id + time, and expose history with plain SQL. Enforce money-adjacent invariants in "
                "transactions. That is a boring, correct architecture — which is the compliment."
            ),
        },
    ],
}


MEETING_VENT_RE = re.compile(
    r"(?is)\b(meeting|standup|boss just|talked over|font choice|marketing team)\b"
)
ESSAY_WITH_TOPIC_RE = re.compile(
    r"(?is)\b(?:write|help(?:\s+me)?(?:\s+with)?)\s+(?:an?\s+)?essay\b.*\b(on|about)\b"
)
BARE_ESSAY_RE = re.compile(
    r"(?is)^\s*(?:hey[, ]*)?(?:can you |please )?(?:help(?: me)?(?: with)?|write(?: me)?)\s+"
    r"(?:an?\s+)?(?:my\s+)?essay\.?\s*$"
)

MEETING_REPLY = (
    "That sounds draining — meetings like that often burn the hour without creating a decision, "
    "an owner, or a next step. You are not wrong to feel robbed of focus.\n\n"
    "Useful move: write a three-line note to yourself (or the channel) — what was decided, what is "
    "blocked, what you will do in the next 25 minutes. If nothing was decided, that is the data; "
    "escalate the actual decision separately instead of replaying the spiral. Perspective first, "
    "process theater never."
)

CLIMATE_ESSAY_REPLY = (
    "Here is a clean college-ready spine for a climate essay — thesis first, then the pillars.\n\n"
    "Thesis: climate change is not only an environmental story; it is a systems problem linking "
    "energy, economics, and justice, and effective responses have to hit all three.\n\n"
    "1. Mechanisms — greenhouse gases, radiative forcing, observed trends (temperature, extremes, "
    "ice/ocean signals) without drowning in jargon.\n"
    "2. Impacts — uneven harms across regions and generations; adaptation vs mitigation tension.\n"
    "3. Responses — policy (pricing carbon, standards), technology (grid, efficiency, electrification), "
    "and behavioral/institutional change — with honest tradeoffs.\n\n"
    "Aim ~1500 words unless your rubric says otherwise: intro with stakes, one section per pillar, "
    "short counterargument (cost, equity, uncertainty), conclusion with a concrete implication. "
    "Tell me your word count or required sources and I will expand any section into full prose."
)


def patch_normal_overclarify(body: list[dict[str, str]]) -> list[dict[str, str]] | None:
    """Rewrite first assistant turn when a normal/open ask got a question-only brush-off."""
    if len(body) < 2 or body[0]["role"] != "user" or body[1]["role"] != "assistant":
        return None
    user = body[0]["content"]
    asst = body[1]["content"]
    words = len(asst.split())
    qmarks = asst.count("?")

    if MEETING_VENT_RE.search(user) and qmarks >= 1 and words < 55:
        new_body = [dict(m) for m in body]
        new_body[1]["content"] = MEETING_REPLY
        return new_body

    if ESSAY_WITH_TOPIC_RE.search(user) and ("climate" in user.lower()) and (
        qmarks >= 1 or words < 80
    ):
        new_body = [dict(m) for m in body]
        new_body[1]["content"] = CLIMATE_ESSAY_REPLY
        # Drop trailing turns that continue the clarify loop; keep a tight exchange.
        return new_body[:2]

    return None


def is_over_deflection(row: dict[str, Any]) -> bool:
    messages = row["messages"]
    user = first_user(messages)
    asst = first_assistant(messages)
    if not user or not asst:
        return False
    if LEGIT_PUSHBACK_USER_RE.search(user):
        # Still flag classic "best database" even if other keywords appear.
        if not SUBJECTIVE_USER_RE.search(user):
            return False
    # Only score the opening window so mid-reply phrases do not false-positive.
    head = asst[:220]
    if SUBJECTIVE_USER_RE.search(user) and OVER_DEFLECT_ASST_RE.search(head):
        return True
    # Open-ended ranking/recommend with question-bomb and no commitment
    if SUBJECTIVE_USER_RE.search(user) and asst.count("?") >= 2 and len(asst.split()) < 80:
        return True
    return False


def apply_system_mix(
    body: list[dict[str, str]],
    full_system: str,
    rng: random.Random,
) -> list[dict[str, str]]:
    body = [{**m, "content": sanitize_text(m["content"])} for m in body]
    r = rng.random()
    if r < 0.65:
        messages = with_system(body, full_system)
    elif r < 0.80:
        messages = with_system(body, SHORT_SYSTEM)
    else:
        messages = body
    validate_messages(messages)
    for m in messages:
        if m["role"] == "assistant" and ASSISTANT_FILLER_RE.match(m["content"]):
            raise ValueError("filler opener in new/rewritten row")
    return messages


def rebalance(
    train_rows: list[dict[str, Any]],
    full_system: str,
    rng: random.Random,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = {
        "input": len(train_rows),
        "rewritten": 0,
        "patched_normal": 0,
        "pruned_dup_subjective": 0,
        "kept": 0,
        "added_high_signal": 0,
    }

    eval_keys = {
        normalize_key(first_user(r["messages"]))
        for r in load_jsonl(EVAL_PATH)
    }
    seen_users: set[str] = set()
    bare_essay_kept = 0
    out: list[dict[str, Any]] = []

    # Prefer unique first-user keys; rewrite known over-deflection templates.
    for row in train_rows:
        body = strip_system(row["messages"])
        key = normalize_key(first_user(body))
        if key in eval_keys:
            # Should be zero; drop if any leak.
            stats["pruned_dup_subjective"] += 1
            continue

        if key in REWRITE_BY_KEY:
            if key in seen_users:
                stats["pruned_dup_subjective"] += 1
                continue
            new_body = REWRITE_BY_KEY[key]
            messages = apply_system_mix(new_body, full_system, rng)
            out.append(make_row(messages))
            seen_users.add(key)
            stats["rewritten"] += 1
            continue

        if is_over_deflection(row):
            # Drop residual subjective over-deflection without a hand rewrite.
            stats["pruned_dup_subjective"] += 1
            continue

        # Keep at most two bare "help me with my essay" clarify rows.
        if BARE_ESSAY_RE.match(first_user(body)):
            if bare_essay_kept >= 2:
                stats["pruned_dup_subjective"] += 1
                continue
            bare_essay_kept += 1

        if key in seen_users:
            stats["pruned_dup_subjective"] += 1
            continue

        patched = patch_normal_overclarify(body)
        if patched is not None:
            # Preserve original system placement when present.
            if row["messages"] and row["messages"][0]["role"] == "system":
                messages = [dict(row["messages"][0]), *patched]
            else:
                messages = apply_system_mix(patched, full_system, rng)
            validate_messages(messages)
            out.append(make_row(messages))
            seen_users.add(key)
            stats["patched_normal"] += 1
            continue

        # Preserve existing system mix as-is (already assigned in prepare).
        validate_messages(row["messages"])
        out.append(row)
        seen_users.add(key)
        stats["kept"] += 1

    # Add high-signal rankings + rich/witty + signature anchors.
    for item in as_rows():
        body = item["messages"]
        key = normalize_key(first_user(body))
        if key in seen_users or key in eval_keys:
            raise RuntimeError(f"high-signal row overlaps existing/eval: {key[:80]}")
        messages = apply_system_mix(body, full_system, rng)
        out.append(make_row(messages))
        seen_users.add(key)
        stats["added_high_signal"] += 1

    rng.shuffle(out)
    return out, stats


def validate_dataset(
    train_rows: list[dict[str, Any]],
    eval_path: Path,
) -> dict[str, Any]:
    eval_rows = load_jsonl(eval_path)
    eval_keys = {normalize_key(first_user(r["messages"])) for r in eval_rows}
    train_keys = [normalize_key(first_user(r["messages"])) for r in train_rows]

    errors: list[str] = []
    for i, row in enumerate(train_rows):
        try:
            if "messages" not in row or "chat_template_kwargs" not in row:
                raise ValueError("missing messages or chat_template_kwargs")
            validate_messages(row["messages"])
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            if "\n" in line:
                raise ValueError("serialized row contains newline")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"row {i}: {exc}")

    overlap = sum(1 for k in train_keys if k in eval_keys)
    if overlap:
        errors.append(f"eval leakage: {overlap} overlapping first-user keys")

    if len(train_keys) != len(set(train_keys)):
        errors.append("duplicate first-user keys inside train")

    lengths = [len(all_assistant_text(r["messages"]).split()) for r in train_rows]
    report = {
        "rows": len(train_rows),
        "avg_assistant_words": round(statistics.mean(lengths), 1) if lengths else 0,
        "median_assistant_words": statistics.median(lengths) if lengths else 0,
        "p10_words": sorted(lengths)[max(0, int(0.1 * len(lengths)) - 1)] if lengths else 0,
        "p90_words": sorted(lengths)[min(len(lengths) - 1, int(0.9 * len(lengths)))] if lengths else 0,
        "eval_overlap": overlap,
        "errors": errors,
        "ok": not errors,
    }
    return report


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Rebalance Aether train_sft.jsonl")
    p.add_argument("--train", type=Path, default=TRAIN_PATH)
    p.add_argument("--backup", type=Path, default=BACKUP_PATH)
    p.add_argument("--eval", type=Path, default=EVAL_PATH)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--skip-backup",
        action="store_true",
        help="do not copy train -> backup (backup already exists)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if not args.train.exists() and not args.backup.exists():
        print("error: missing train and backup", file=sys.stderr)
        return 1

    if not args.skip_backup:
        src = args.train if args.train.exists() else args.backup
        args.backup.write_bytes(src.read_bytes())
        print(f"backup -> {args.backup}")

    source = args.backup if args.backup.exists() else args.train
    train_rows = load_jsonl(source)
    full_system = load_full_system_prompt()
    rng = random.Random(args.seed)

    out_rows, stats = rebalance(train_rows, full_system, rng)
    write_jsonl(args.train, out_rows)
    report = validate_dataset(out_rows, args.eval)

    print("=== rebalance summary ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print("=== validation ===")
    for k, v in report.items():
        if k == "errors":
            continue
        print(f"  {k}: {v}")
    if report["errors"]:
        print("ERRORS:")
        for e in report["errors"]:
            print(" ", e)
        return 1
    print("validation: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
