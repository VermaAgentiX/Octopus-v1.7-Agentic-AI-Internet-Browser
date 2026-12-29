"""Smart session-isolated context manager with compaction, deduplication, and workspace cache."""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from octopus.config import ROOT_DIR


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass
class ConversationTurn:
    """Single message turn inside an isolated session."""

    role: str  # "user" | "assistant" | "system"
    content: str
    intent_category: str = ""
    entities: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    tokens: int = 0

    def __post_init__(self) -> None:
        if self.tokens <= 0:
            self.tokens = estimate_tokens(self.content)


@dataclass
class SessionContext:
    """Isolated conversation state for a single workspace/conversation session."""

    session_id: str
    turns: list[ConversationTurn] = field(default_factory=list)
    rolling_summary: str = ""
    pinned_facts: list[str] = field(default_factory=list)
    last_hud_type: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


_WORD_RE = re.compile(r"[a-zA-Z0-9_]{3,}")


class ContextManager:
    """Manages isolated conversation sessions, compaction, workspace summary cache, and token budgets."""

    def __init__(
        self,
        *,
        max_recent_turns: int = 6,
        max_context_tokens: int = 2200,
        workspace_root: Path = ROOT_DIR,
    ) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, SessionContext] = {}
        self._active_session_id = "default"
        self._max_recent_turns = max(2, int(max_recent_turns))
        self._max_context_tokens = max(400, int(max_context_tokens))
        self._workspace_root = Path(workspace_root)
        self._project_summary_cache: Optional[str] = None
        self._project_summary_ts: float = 0.0
        self._project_cache_ttl = 60.0

    @property
    def active_session_id(self) -> str:
        with self._lock:
            return self._active_session_id

    def set_active_session(self, session_id: str) -> str:
        sid = (session_id or "default").strip() or "default"
        with self._lock:
            self._active_session_id = sid
            self._sessions.setdefault(sid, SessionContext(session_id=sid))
        return sid

    def new_session(self, prefix: str = "sess") -> str:
        sid = f"{prefix}-{int(time.time() * 1000) % 10_000_000}"
        return self.set_active_session(sid)

    def clear_session(self, session_id: str | None = None) -> None:
        sid = session_id or self._active_session_id
        with self._lock:
            self._sessions[sid] = SessionContext(session_id=sid)

    def add_turn(
        self,
        role: str,
        content: str,
        *,
        session_id: str | None = None,
        intent_category: str = "",
        entities: list[str] | None = None,
        sources: list[dict[str, str]] | None = None,
    ) -> ConversationTurn:
        sid = session_id or self._active_session_id
        clean = " ".join((content or "").split()) if role == "user" else (content or "").strip()
        turn = ConversationTurn(
            role=role,
            content=clean[:3500],
            intent_category=intent_category,
            entities=list(entities or []),
            sources=list(sources or []),
        )
        with self._lock:
            sess = self._sessions.setdefault(sid, SessionContext(session_id=sid))
            # Deduplicate exact repeated consecutive user/assistant turns
            if sess.turns and sess.turns[-1].role == role and sess.turns[-1].content == turn.content:
                sess.updated_at = time.time()
                return sess.turns[-1]
            sess.turns.append(turn)
            sess.updated_at = time.time()
            self._compact_if_needed(sess)
        return turn

    def pin_fact(self, fact: str, *, session_id: str | None = None) -> None:
        sid = session_id or self._active_session_id
        cleaned = " ".join((fact or "").split()).strip()
        if not cleaned:
            return
        with self._lock:
            sess = self._sessions.setdefault(sid, SessionContext(session_id=sid))
            if cleaned not in sess.pinned_facts:
                sess.pinned_facts.append(cleaned[:240])
                if len(sess.pinned_facts) > 12:
                    sess.pinned_facts = sess.pinned_facts[-12:]

    def _compact_if_needed(self, sess: SessionContext) -> None:
        """Compact older turns into a concise rolling summary when exceeding limits."""
        total_tokens = sum(t.tokens for t in sess.turns) + estimate_tokens(sess.rolling_summary)
        while len(sess.turns) > self._max_recent_turns * 2 or (
            len(sess.turns) > 4 and total_tokens > self._max_context_tokens
        ):
            old = sess.turns.pop(0)
            snippet = " ".join(old.content.split())[:140]
            line = f"{old.role}: {snippet}"
            if sess.rolling_summary:
                parts = [p for p in sess.rolling_summary.splitlines() if p.strip()]
                if line not in parts:
                    parts.append(line)
                # Keep rolling summary tightly bounded
                sess.rolling_summary = "\n".join(parts[-6:])[:900]
            else:
                sess.rolling_summary = line[:900]
            total_tokens = sum(t.tokens for t in sess.turns) + estimate_tokens(sess.rolling_summary)

    def get_compact_project_summary(self, *, force_refresh: bool = False) -> str:
        """Return cached, lightweight metadata summary of the local Octopus workspace."""
        now = time.monotonic()
        with self._lock:
            if (
                not force_refresh
                and self._project_summary_cache is not None
                and (now - self._project_summary_ts) < self._project_cache_ttl
            ):
                return self._project_summary_cache

        root = self._workspace_root
        top_dirs: list[str] = []
        pkg_modules: list[str] = []
        try:
            for item in sorted(root.iterdir()):
                if item.name.startswith(".") or item.name in {"__pycache__", ".venv", "venv"}:
                    continue
                if item.is_dir():
                    top_dirs.append(item.name)
            pkg = root / "octopus"
            if pkg.is_dir():
                for sub in sorted(pkg.iterdir()):
                    if sub.is_dir() and not sub.name.startswith("__"):
                        py_count = sum(1 for _ in sub.glob("*.py"))
                        pkg_modules.append(f"octopus/{sub.name} ({py_count} py)")
        except OSError:
            pass

        summary = (
            f"Workspace: {root.name} | Dirs: {', '.join(top_dirs[:10])} | "
            f"Modules: {', '.join(pkg_modules[:14])}"
        )
        with self._lock:
            self._project_summary_cache = summary
            self._project_summary_ts = now
        return summary

    def build_prompt_context(
        self,
        query: str,
        *,
        session_id: str | None = None,
        include_project_summary: bool = False,
        max_tokens: int = 1200,
    ) -> dict[str, Any]:
        """Build deduplicated, token-budgeted context specifically relevant to `query`."""
        sid = session_id or self._active_session_id
        q_words = set(w.lower() for w in _WORD_RE.findall(query or ""))

        with self._lock:
            sess = self._sessions.get(sid)
            turns = list(sess.turns) if sess else []
            summary = sess.rolling_summary if sess else ""
            pinned = list(sess.pinned_facts) if sess else []

        # Score turns by recency + lexical relevance so irrelevant history isn't sent blindly
        chosen_turns: list[ConversationTurn] = []
        budget = max(250, int(max_tokens))
        used_tokens = 0

        if summary:
            used_tokens += estimate_tokens(summary)

        # Always keep the latest 2 turns for natural follow-up continuity, plus relevant older turns
        recent_tail = turns[-2:] if len(turns) >= 2 else turns[:]
        older = turns[:-2] if len(turns) > 2 else []

        scored_older: list[tuple[int, ConversationTurn]] = []
        for t in older:
            t_words = set(w.lower() for w in _WORD_RE.findall(t.content))
            overlap = len(q_words & t_words)
            if overlap > 0:
                scored_older.append((overlap, t))
        scored_older.sort(key=lambda pair: pair[0], reverse=True)

        seen_texts: set[str] = set()
        for t in recent_tail + [pair[1] for pair in scored_older[:3]]:
            key = t.content[:120]
            if key in seen_texts:
                continue
            if used_tokens + t.tokens > budget and chosen_turns:
                continue
            seen_texts.add(key)
            chosen_turns.append(t)
            used_tokens += t.tokens

        # Sort chosen turns chronologically
        chosen_turns.sort(key=lambda t: t.timestamp)

        proj_summary = self.get_compact_project_summary() if include_project_summary else ""
        if proj_summary:
            used_tokens += estimate_tokens(proj_summary)

        parts: list[str] = []
        if pinned:
            parts.append("Pinned Context: " + " | ".join(pinned))
        if summary:
            parts.append("Earlier Summary:\n" + summary)
        if proj_summary:
            parts.append("Project Context: " + proj_summary)
        if chosen_turns:
            history_lines = [f"{t.role.upper()}: {t.content[:600]}" for t in chosen_turns]
            parts.append("Relevant History:\n" + "\n".join(history_lines))

        context_text = "\n\n".join(parts)
        return {
            "session_id": sid,
            "context_text": context_text,
            "turn_count": len(turns),
            "included_turns": len(chosen_turns),
            "estimated_tokens": estimate_tokens(context_text),
            "payload_bytes": len(context_text.encode("utf-8")),
        }

    def session_stats(self, session_id: str | None = None) -> dict[str, Any]:
        sid = session_id or self._active_session_id
        with self._lock:
            sess = self._sessions.get(sid)
            if not sess:
                return {"session_id": sid, "turns": 0, "tokens": 0, "has_summary": False}
            return {
                "session_id": sid,
                "turns": len(sess.turns),
                "tokens": sum(t.tokens for t in sess.turns) + estimate_tokens(sess.rolling_summary),
                "has_summary": bool(sess.rolling_summary),
                "pinned_count": len(sess.pinned_facts),
            }
