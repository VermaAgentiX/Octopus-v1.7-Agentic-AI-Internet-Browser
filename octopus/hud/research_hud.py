"""B. Research HUD — progressive findings, source cards, confidence, images, and timeline."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtWidgets import QLabel, QTextBrowser, QVBoxLayout, QWidget

from octopus.animations.animation_manager import AnimationManager
from octopus.components.activity_timeline import ActivityTimelineWidget
from octopus.components.source_card import SourceCardWidget
from octopus.hud.base_hud import BaseHoloHud


class ResearchHud(BaseHoloHud):
    """Specialized HUD for deep research, news, web investigation, and comparisons."""

    def __init__(
        self,
        *,
        hud_id: str = "hud-research",
        title: str = "INTELLIGENCE RESEARCH",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="research",
            title=title,
            accent_color="#00FFD1",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(620, 520)

        self._lbl_topic = QLabel("Awaiting research target...", self._body_host)
        self._lbl_topic.setWordWrap(True)
        self._lbl_topic.setStyleSheet(
            "color: #00FFD1; background: rgba(7, 22, 34, 210); border: 1px solid #13475E; "
            "border-radius: 5px; padding: 6px 10px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px;"
        )
        self._body_layout.addWidget(self._lbl_topic)

        self._summary_view = QTextBrowser(self._body_host)
        self._summary_view.setMinimumHeight(110)
        self._summary_view.setOpenExternalLinks(False)
        self._summary_view.setOpenLinks(False)
        self._summary_view.anchorClicked.connect(lambda url: self.emit_source_click(url.toString(), ""))
        self._summary_view.setStyleSheet(
            "QTextBrowser { background: rgba(5, 18, 28, 215); color: #DFFCF8; border: 1px solid #13475E; "
            "border-radius: 6px; padding: 8px; font-family: 'Segoe UI', sans-serif; font-size: 12.5px; }"
        )
        self._body_layout.addWidget(self._summary_view)

        self._sources_header = QLabel("◈ VERIFIED SOURCES (0)", self._body_host)
        self._sources_header.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        self._body_layout.addWidget(self._sources_header)

        self._sources_box = QWidget(self._body_host)
        self._sources_lay = QVBoxLayout(self._sources_box)
        self._sources_lay.setContentsMargins(0, 0, 0, 0)
        self._sources_lay.setSpacing(6)
        self._body_layout.addWidget(self._sources_box)

        self._timeline = ActivityTimelineWidget(self._body_host)
        self._timeline.hide()
        self._body_layout.addWidget(self._timeline)

        self._source_cards: list[tuple[str, SourceCardWidget]] = []
        self._has_timeline_events = False

    def apply_density_state(self, state: str) -> None:
        """Show compact essentials at rest and reveal full sources + timeline on expand/maximize."""
        is_compact = state == "compact"
        for idx, (_hay, card) in enumerate(self._source_cards):
            if is_compact and idx >= 3:
                card.hide()
            else:
                card.show()
        if self._has_timeline_events:
            self._timeline.setVisible(not is_compact)

    def set_topic(self, topic: str, *, mode: str = "parallel_search_and_llm") -> None:
        self.set_title(f"Research // {topic[:42]}")
        self._lbl_topic.setText(f"TOPIC: {topic}  ·  MODE: {mode.upper()}")
        self.set_status("SEARCHING", "#FF9D35")

    def set_sources(self, sources: list[dict[str, Any]]) -> None:
        while self._sources_lay.count():
            item = self._sources_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._source_cards.clear()

        for s in sources or []:
            title = str(s.get("title") or "")
            url = str(s.get("url") or "")
            snip = str(s.get("snippet") or "")
            src_id = str(s.get("source_id") or s.get("id") or "").strip()
            card = SourceCardWidget(
                title,
                url,
                snippet=snip,
                source=str(s.get("source") or ""),
                credibility=str(s.get("credibility") or "web"),
                verified=bool(s.get("verified", False)),
                source_id=src_id,
                originating_hud_id=self.hud_id,
                originating_hud_title=self._title,
                research_session_id=self.research_session_id,
                on_open=lambda u, t, sid=src_id: self.emit_source_click(u, t, source_id=sid),
                parent=self._sources_box,
            )
            self._sources_lay.addWidget(card)
            self._source_cards.append((f"{title} {snip} {url}".lower(), card))
        self._sources_header.setText(f"◈ VERIFIED SOURCES ({len(self._source_cards)})")

    def set_findings(self, summary_markdown: str, findings: list[dict[str, Any]] | None = None, *, is_final: bool = True) -> None:
        self._summary_view.setMarkdown(summary_markdown or "")
        self.set_copy_text(summary_markdown or "")
        if findings:
            norm_events = []
            for f in findings:
                raw_st = str(f.get("verification_status") or f.get("status") or "PRELIMINARY").upper()
                if raw_st == "VERIFIED" and not (f.get("source") or f.get("source_url") or f.get("evidence")):
                    raw_st = "UNVERIFIED"
                title = str(f.get("title") or f.get("claim") or "Finding")
                ev = str(f.get("evidence") or f.get("summary") or "")
                src = str(f.get("source") or "")
                detail = f"[{raw_st}] {ev}" + (f" ({src})" if src else "")
                norm_events.append(
                    {
                        "title": title,
                        "status": raw_st.lower().replace("_", " "),
                        "detail": detail.strip(),
                    }
                )
            self._timeline.set_events(norm_events)
            self._has_timeline_events = True
            self._timeline.setVisible(self._density_state != "compact")
        self.set_status("COMPLETE" if is_final else "SYNTHESIZING", "#00FF91" if is_final else "#00E5FF")

    def apply_search_filter(self, query: str) -> None:
        q = (query or "").strip().lower()
        for haystack, card in self._source_cards:
            card.setVisible(not q or q in haystack)
