"""Structural payload diffing and fast equality helpers for incremental HUD updates."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def compute_payload_diff(old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, Any]:
    """Compare two visualization payload dictionaries and summarize key-level changes.

    Returns a dictionary containing:
    - ``identical``: True when old and new have identical keys and values.
    - ``changed_keys``: Sorted list of top-level keys added or modified.
    - ``removed_keys``: Sorted list of top-level keys removed in ``new``.
    - ``patch``: Subset dict of ``new`` containing only ``changed_keys``.
    """
    old_d = old if isinstance(old, dict) else {}
    new_d = new if isinstance(new, dict) else {}

    changed_keys: list[str] = []
    removed_keys: list[str] = []
    patch: dict[str, Any] = {}

    for k, nv in new_d.items():
        if k not in old_d or old_d[k] != nv:
            changed_keys.append(k)
            patch[k] = nv

    for k in old_d:
        if k not in new_d:
            removed_keys.append(k)

    changed_keys.sort()
    removed_keys.sort()
    return {
        "identical": not changed_keys and not removed_keys,
        "changed_keys": changed_keys,
        "removed_keys": removed_keys,
        "patch": patch,
    }


def payload_digest(payload: Any) -> str:
    """Return a short deterministic SHA-256 prefix for structured payload caching."""
    try:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    except Exception:
        raw = repr(payload)
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:16]
