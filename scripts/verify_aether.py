#!/usr/bin/env python3
"""Print llama-server launch command and run a 5-prompt Aether regression.

Optimized for RX 9060 XT local serving via llama.cpp (Vulkan/ROCm backend):
  -ngl 99 -c 4096 --reasoning off

Example:
  py scripts/verify_aether.py --print-cmd
  py scripts/verify_aether.py --base-url http://127.0.0.1:8080/v1
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GGUF = ROOT / "exports" / "aether-qwen3.5-9b-v4-Q4_K_M.gguf"
DEFAULT_SYSTEM = ROOT / "deploy" / "aether_system_prompt.txt"

PROMPTS: list[tuple[str, str]] = [
    (
        "short",
        "In one short paragraph: what is an idempotency key and when do I need one?",
    ),
    (
        "multi",
        "Compare Redis vs Postgres for session storage on a small SaaS. Use bullets.",
    ),
    (
        "multi",
        "Rank three ways to cut p99 latency on an API that suddenly got chatty after a release.",
    ),
    (
        "short",
        "Explain TCP vs UDP like I'm smart but tired — keep it under 100 words.",
    ),
    (
        "multi",
        "Which fits a 6-person team shipping weekly: modular monolith or six microservices? Tradeoffs.",
    ),
]


def build_llama_server_cmd(
    gguf: Path,
    *,
    host: str,
    port: int,
    ngl: int,
    ctx: int,
    extra: list[str],
) -> list[str]:
    cmd = [
        "llama-server",
        "-m",
        str(gguf),
        "--host",
        host,
        "--port",
        str(port),
        "-ngl",
        str(ngl),
        "-c",
        str(ctx),
        "--reasoning",
        "off",
    ]
    cmd.extend(extra)
    return cmd


def load_system(path: Path) -> str:
    if not path.exists():
        return "You are Aether, an AI assistant developed by Sublayer AI."
    return path.read_text(encoding="utf-8").strip()


def chat_completion(
    base_url: str,
    *,
    model: str,
    system: str,
    user: str,
    temperature: float,
    top_p: float,
    top_k: int,
    presence_penalty: float,
    max_tokens: int,
    timeout_s: float,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": temperature,
        "top_p": top_p,
        "top_k": top_k,
        "presence_penalty": presence_penalty,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        # Explicitly omit tools — regression must not inject a tools array.
    }
    data = json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urlopen(req, timeout=timeout_s) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    elapsed = time.perf_counter() - t0
    body["_elapsed_s"] = elapsed
    return body


def extract_text(body: dict[str, Any]) -> str:
    choices = body.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return content
    return ""


def completion_tokens(body: dict[str, Any]) -> int:
    usage = body.get("usage") or {}
    for key in ("completion_tokens", "output_tokens"):
        if isinstance(usage.get(key), int):
            return usage[key]
    return 0


def check_response(kind: str, text: str) -> list[str]:
    issues: list[str] = []
    if not text.strip():
        issues.append("empty_content")
    if "<|im_start|>" in text or "<|im_end|>" in text:
        issues.append("chatml_bleed")
    if "<think>" in text.lower() or "</think>" in text.lower():
        issues.append("think_bleed")
    if "No tool needed" in text or "<tool_call" in text:
        issues.append("tool_phrase")
    low = text.lstrip().lower()
    if low.startswith(("here are", "here's a summary", "summary:", "the key takeaway is")):
        issues.append("corporate_filler")
    if kind == "multi":
        has_scan = ("###" in text) or ("- **" in text) or ("1. **" in text)
        if not has_scan:
            issues.append("missing_scannable_format")
        if len(text.split()) < 80:
            issues.append("multi_too_short")
    return issues


def main() -> int:
    p = argparse.ArgumentParser(description="Aether v4 llama-server launch + regression")
    p.add_argument("--gguf", type=Path, default=DEFAULT_GGUF)
    p.add_argument("--system", type=Path, default=DEFAULT_SYSTEM)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--ngl", type=int, default=99)
    p.add_argument("--ctx", type=int, default=4096)
    p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="aether-qwen3.5-9b-v4")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--top-p", type=float, default=0.8)
    p.add_argument("--top-k", type=int, default=20)
    p.add_argument("--presence-penalty", type=float, default=1.5)
    p.add_argument("--max-tokens", type=int, default=700)
    p.add_argument("--min-tok-s", type=float, default=40.0)
    p.add_argument("--timeout", type=float, default=180.0)
    p.add_argument("--print-cmd", action="store_true", help="Only print llama-server command")
    p.add_argument("--extra-server-arg", action="append", default=[], help="Extra llama-server args")
    args = p.parse_args()

    cmd = build_llama_server_cmd(
        args.gguf,
        host=args.host,
        port=args.port,
        ngl=args.ngl,
        ctx=args.ctx,
        extra=args.extra_server_arg,
    )
    # Windows-friendly quoted form + raw argv list.
    quoted = " ".join(f'"{c}"' if (" " in c or "\\" in c) else c for c in cmd)
    print("=== llama-server (RX 9060 XT) ===")
    print(quoted)
    print()
    print("argv:", cmd)
    print()
    print("Notes:")
    print(f"  GGUF path: {args.gguf}")
    print("  -ngl 99  -> offload as many layers as VRAM allows")
    print("  -c 4096  -> match training max_seq_length")
    print("  --reasoning off -> keep ChatML / thinking disabled at serve time")
    print("  Do not pass a tools array to /v1/chat/completions for this regression.")
    print()

    if args.print_cmd:
        return 0

    system = load_system(args.system)
    results: list[dict[str, Any]] = []
    failures = 0

    print("=== regression (5 prompts) ===")
    for i, (kind, prompt) in enumerate(PROMPTS, start=1):
        print(f"\n[{i}/{len(PROMPTS)}] ({kind}) {prompt[:80]}...")
        try:
            body = chat_completion(
                args.base_url,
                model=args.model,
                system=system,
                user=prompt,
                temperature=args.temperature,
                top_p=args.top_p,
                top_k=args.top_k,
                presence_penalty=args.presence_penalty,
                max_tokens=args.max_tokens,
                timeout_s=args.timeout,
            )
        except HTTPError as exc:
            print(f"  FAIL HTTP {exc.code}: {exc.read()[:200]!r}")
            failures += 1
            continue
        except URLError as exc:
            print(f"  FAIL connect: {exc}")
            print("  Start llama-server first (see command above), then re-run.")
            failures += 1
            return 1

        text = extract_text(body)
        n_tok = completion_tokens(body)
        elapsed = float(body.get("_elapsed_s") or 0.0)
        tok_s = (n_tok / elapsed) if elapsed > 0 and n_tok > 0 else 0.0
        # Fallback estimate if usage missing: ~1.3 tokens/word.
        if tok_s == 0.0 and elapsed > 0 and text:
            tok_s = (len(text.split()) * 1.3) / elapsed
            n_tok = int(len(text.split()) * 1.3)

        issues = check_response(kind, text)
        if tok_s < args.min_tok_s:
            issues.append(f"slow_tok_s:{tok_s:.1f}")

        finish = ((body.get("choices") or [{}])[0]).get("finish_reason")
        ok = not issues
        status = "OK" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"  {status}  finish={finish}  toks~{n_tok}  {tok_s:.1f} tok/s  words={len(text.split())}")
        if issues:
            print(f"  issues: {', '.join(issues)}")
        preview = text.replace("\n", " / ")[:220]
        print(f"  preview: {preview}")

        results.append(
            {
                "kind": kind,
                "prompt": prompt,
                "ok": ok,
                "issues": issues,
                "tok_s": tok_s,
                "finish_reason": finish,
                "words": len(text.split()),
            }
        )

    print("\n=== summary ===")
    print(f"passed: {sum(1 for r in results if r['ok'])}/{len(PROMPTS)}")
    if results:
        avg = sum(r["tok_s"] for r in results) / len(results)
        print(f"avg tok/s: {avg:.1f} (target >= {args.min_tok_s})")
    print("checks: clean stops (no <|im_end|> bleed), no tool phrases, scannable multi-option replies")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
