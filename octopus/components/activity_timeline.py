"""Observable execution timeline widget for agent steps, tools, and findings."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class ActivityTimelineWidget(QFrame):
    """Vertical chronological timeline displaying real agent/tool steps or findings."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            "ActivityTimelineWidget { background-color: rgba(4, 16, 26, 180); "
            "border: 1px solid #13475E; border-radius: 6px; }"
        )
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(10, 8, 10, 8)
        self._lay.setSpacing(6)
        self._items: list[QWidget] = []

    def clear(self) -> None:
        for w in self._items:
            w.setParent(None)
            w.deleteLater()
        self._items.clear()

    def set_events(self, events: list[dict[str, Any]]) -> None:
        self.clear()
        for ev in events:
            self.add_event(
                title=str(ev.get("title") or ev.get("tool") or ev.get("action") or "Step"),
                status=str(ev.get("status") or "completed"),
                timestamp=str(ev.get("date") or ev.get("timestamp") or ""),
                detail=str(ev.get("summary") or ev.get("detail") or ""),
            )

    def add_event(
        self,
        *,
        title: str,
        status: str = "running",
        timestamp: str = "",
        detail: str = "",
    ) -> None:
        st = status.lower()
        col = (
            "#00FF91"
            if st in {"completed", "done", "success", "verified"}
            else "#FF5263"
            if st in {"failed", "error", "cancelled"}
            else "#FF9D35"
            if st in {"running", "active"}
            else "#00E5FF"
        )
        row = QFrame(self)
        row.setStyleSheet(
            f"QFrame {{ background: rgba(7, 22, 34, 195); border-left: 2px solid {col}; border-radius: 4px; }}"
        )
        rl = QVBoxLayout(row)
        rl.setContentsMargins(8, 5, 8, 5)
        rl.setSpacing(2)

        hdr = QHBoxLayout()
        dot = QLabel("●", row)
        dot.setStyleSheet(f"color: {col}; font-size: 9px; background: transparent; border: none;")
        hdr.addWidget(dot)

        lbl_t = QLabel(title, row)
        lbl_t.setStyleSheet(
            "color: #E8FCFF; font-family: 'Segoe UI', sans-serif; font-size: 11px; font-weight: 600; background: transparent; border: none;"
        )
        hdr.addWidget(lbl_t, 1)

        if timestamp:
            lbl_ts = QLabel(timestamp[:19], row)
            lbl_ts.setStyleSheet(
                "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; background: transparent; border: none;"
            )
            hdr.addWidget(lbl_ts)

        lbl_st = QLabel(st.upper(), row)
        lbl_st.setStyleSheet(
            f"color: {col}; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; background: transparent; border: none;"
        )
        hdr.addWidget(lbl_st)
        rl.addLayout(hdr)

        if detail:
            lbl_d = QLabel(detail[:220], row)
            lbl_d.setWordWrap(True)
            lbl_d.setStyleSheet(
                "color: #98CBD6; font-family: 'Segoe UI', sans-serif; font-size: 10px; background: transparent; border: none;"
            )
            rl.addWidget(lbl_d)

        self._lay.addWidget(row)
        self._items.append(row)
