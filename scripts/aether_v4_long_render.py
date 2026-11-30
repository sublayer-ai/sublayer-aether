#!/usr/bin/env python3
"""Render long-form Aether responses from structured specs."""

from __future__ import annotations

from prepare_dataset import sanitize_text


def _bullets_opt(header: str, mech: str, trade: str, fit: str) -> tuple[str, list[str]]:
    return (
        header,
        [
            f"- **Mechanics:** {mech}",
            f"- **Tradeoffs:** {trade}",
            f"- **Fit:** {fit}",
        ],
    )


def _bullets_lead(header: str, items: list[str]) -> tuple[str, list[str]]:
    return (header, [f"- **Lead:** {t}" for t in items])


def render_spec(
    intro: str,
    blocks: list[tuple[str, list[str]]],
    closer: str = "",
) -> str:
    parts = [intro.strip(), ""]
    for header, bullets in blocks:
        parts.append(header)
        parts.extend(bullets)
        parts.append("")
    if closer:
        parts.append(closer.strip())
    text = sanitize_text("\n".join(parts).strip())
    words = text.split()
    if len(words) > 450:
        text = " ".join(words[:445]) + "."
    return text


def spec_opt(
    intro: str,
    options: list[tuple[str, str, str, str]],
    decide_header: str,
    decide_leads: list[str],
    closer: str = "",
) -> str:
    blocks = [_bullets_opt(f"### {title}", m, t, f) for title, m, t, f in options]
    blocks.append(_bullets_lead(decide_header, decide_leads))
    return render_spec(intro, blocks, closer)


def spec_lead(
    intro: str,
    sections: list[tuple[str, list[str]]],
    closer: str = "",
) -> str:
    blocks = [_bullets_lead(h, items) for h, items in sections]
    return render_spec(intro, blocks, closer)


__all__ = ["render_spec", "spec_opt", "spec_lead", "_bullets_opt", "_bullets_lead"]