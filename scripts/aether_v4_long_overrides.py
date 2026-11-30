#!/usr/bin/env python3
"""Hand-authored long responses keyed by first user string."""

from __future__ import annotations

# Merged from chunk modules at import time.
from aether_v4_long_chunks.chunk_a import CHUNK as _A  # noqa: WPS433
from aether_v4_long_chunks.chunk_b import CHUNK as _B
from aether_v4_long_chunks.chunk_c import CHUNK as _C
from aether_v4_long_chunks.chunk_d import CHUNK as _D
from aether_v4_long_chunks.chunk_e import CHUNK as _E
from aether_v4_long_chunks.chunk_f import CHUNK as _F
from aether_v4_long_chunks.chunk_g import CHUNK as _G
from aether_v4_long_chunks.chunk_h import CHUNK as _H
from aether_v4_long_chunks.chunk_i import CHUNK as _I
from aether_v4_long_supplement import supplement

LONG_OVERRIDES: dict[str, str] = {}
for part in (_A, _B, _C, _D, _E, _F, _G, _H, _I):
    for key, text in part.items():
        LONG_OVERRIDES[key] = supplement(key, text)

__all__ = ["LONG_OVERRIDES"]