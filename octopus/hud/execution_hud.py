"""HUD 2 — Live Execution Plan & Parallel Tool Activity HUD."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from octopus.animations.animation_manager import AnimationManager
from octopus.hud.base_hud import BaseHoloHud


class ExecutionPlanHud(BaseHoloHud):
    """Displays real execution plan steps, dependencies, parallel MCP tool calls, and errors."""

    pause_updates_toggled = Signal(bool)

    def __init__(
        self,
        *,
        hud_id: str = "hud-execution",
        title: str = "LIVE EXECUTION & PLAN",
        animation_manager: Optional[AnimationManager] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            hud_id=hud_id,
            hud_category="execution",
            title=title,
            accent_color="#00FFD1",
            animation_manager=animation_manager,
            parent=parent,
        )
        self.resize(580, 500)
        self._show_inputs = True
        self._show_outputs = True
        self._paused = False
        self._filter_query = ""
        self._last_task_snapshot: dict[str, Any] = {}

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)
        self._lbl_summary = QLabel("STAGE: STANDBY  ·  0 STEPS  ·  0 TOOLS", self._body_host)
        self._lbl_summary.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        ctrl_row.addWidget(self._lbl_summary, 1)

        self._btn_pause = QPushButton("PAUSE UI", self._body_host)
        self._btn_pause.setCheckable(True)
        self._btn_pause.setStyleSheet(
            "QPushButton { background: rgba(11, 30, 46, 210); color: #FFB547; border: 1px solid #13475E; "
            "border-radius: 4px; padding: 2px 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9px; font-weight: 700; }"
            "QPushButton:checked { background: rgba(255, 181, 71, 0.22); border-color: #FFB547; }"
        )
        self._btn_pause.toggled.connect(self._on_pause_toggled)
        ctrl_row.addWidget(self._btn_pause)
        self._body_layout.addLayout(ctrl_row)

        self._lbl_plan_head = QLabel("◈ EXECUTION PLAN", self._body_host)
        self._lbl_plan_head.setStyleSheet(
            "color: #00FFD1; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        self._body_layout.addWidget(self._lbl_plan_head)

        self._plan_box = QWidget(self._body_host)
        self._plan_lay = QVBoxLayout(self._plan_box)
        self._plan_lay.setContentsMargins(0, 0, 0, 0)
        self._plan_lay.setSpacing(5)
        self._body_layout.addWidget(self._plan_box)

        self._lbl_tools_head = QLabel("◈ TOOL ACTIVITY (0)", self._body_host)
        self._lbl_tools_head.setStyleSheet(
            "color: #00E5FF; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; font-weight: 700; background: transparent;"
        )
        self._body_layout.addWidget(self._lbl_tools_head)

        self._tools_box = QWidget(self._body_host)
        self._tools_lay = QVBoxLayout(self._tools_box)
        self._tools_lay.setContentsMargins(0, 0, 0, 0)
        self._tools_lay.setSpacing(6)
        self._body_layout.addWidget(self._tools_box)

        self._plan_widgets: dict[str, QFrame] = {}
        self._tool_widgets: dict[str, tuple[QFrame, QLabel, QLabel]] = {}

    def _on_pause_toggled(self, checked: bool) -> None:
        self._paused = bool(checked)
        self._btn_pause.setText("RESUME UI" if checked else "PAUSE UI")
        self.pause_updates_toggled.emit(self._paused)

    def set_detail_visibility(self, *, show_inputs: bool, show_outputs: bool) -> None:
        self._show_inputs = bool(show_inputs)
        self._show_outputs = bool(show_outputs)
        if self._last_task_snapshot:
            self.update_from_task(self._last_task_snapshot)

    @staticmethod
    def _clear_layout(lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def update_from_task(self, task: dict[str, Any]) -> None:
        if not task or self._paused:
            return
        self._last_task_snapshot = task
        self.request_id = str(task.get("task_id") or self.request_id)
        stage = str(task.get("stage") or "running").upper()
        status = str(task.get("status") or "running").upper()
        dur_ms = task.get("duration_ms")
        dur_txt = f"  ·  {float(dur_ms):.0f}ms" if dur_ms is not None else ""

        steps = list(task.get("plan_steps") or [])
        tools = list(task.get("tool_calls") or [])
        self._lbl_summary.setText(f"STAGE: {stage}  ·  {len(steps)} STEPS  ·  {len(tools)} TOOLS{dur_txt}")

        st_color = "#00FF91" if status == "COMPLETED" else ("#FF5263" if status in {"FAILED", "CANCELLED"} else "#FF9D35")
        self.set_status(status, st_color)

        # Render plan steps cleanly
        self._clear_layout(self._plan_lay)
        self._plan_widgets.clear()
        for idx, s in enumerate(steps):
            st = str(s.get("status") or "pending").lower()
            badge_col = {
                "completed": "#00FF91",
                "active": "#00E5FF",
                "failed": "#FF5263",
                "skipped": "#83BFCB",
            }.get(st, "#FFB547")
            card = QFrame(self._plan_box)
            card.setStyleSheet(
                f"QFrame {{ background: rgba(7, 22, 34, 215); border: 1px solid #13475E; "
                f"border-left: 3px solid {badge_col}; border-radius: 5px; }}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(8, 5, 8, 5)
            cl.setSpacing(2)
            deps = s.get("depends_on") or []
            dep_str = f"  (deps: {', '.join(str(d) for d in deps)})" if deps else ""
            lbl = QLabel(f"{idx + 1}. [{st.upper()}] {s.get('title', '')}{dep_str}", card)
            lbl.setWordWrap(True)
            lbl.setStyleSheet(
                f"color: {badge_col if st in {'active', 'failed'} else '#E8FCFF'}; "
                "font-family: 'Segoe UI', sans-serif; font-size: 11px; font-weight: 600; border: none; background: transparent;"
            )
            cl.addWidget(lbl)
            if s.get("detail"):
                dl = QLabel(str(s["detail"]), card)
                dl.setWordWrap(True)
                dl.setStyleSheet(
                    "color: #83BFCB; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9.5px; border: none; background: transparent;"
                )
                cl.addWidget(dl)
            if self._filter_query and self._filter_query not in lbl.text().lower():
                card.hide()
            self._plan_lay.addWidget(card)
            self._plan_widgets[str(s.get("step_id") or idx)] = card

        # Update tool cards in place by call_id so concurrent calls never duplicate
        self._lbl_tools_head.setText(f"◈ TOOL ACTIVITY ({len(tools)})")
        seen_ids: set[str] = set()
        for t in tools:
            cid = str(t.get("call_id") or t.get("tool_name"))
            seen_ids.add(cid)
            tst = str(t.get("status") or "running").lower()
            tcol = {
                "completed": "#00FF91",
                "running": "#00E5FF",
                "retrying": "#FFB547",
                "failed": "#FF5263",
            }.get(tst, "#00E5FF")
            tdur = f" · {float(t['duration_ms']):.0f}ms" if t.get("duration_ms") is not None else ""
            retries = f" · retry #{t['retry_count']}" if t.get("retry_count") else ""
            hdr_txt = f"{t.get('tool_name', 'tool')}  [{t.get('mcp_server', 'octopus')}]  ·  {tst.upper()}{tdur}{retries}"

            lines: list[str] = []
            if t.get("purpose"):
                lines.append(f"Purpose: {t['purpose']}")
            if self._show_inputs and t.get("input_summary"):
                lines.append(f"Input: {t['input_summary']}")
            if self._show_outputs and t.get("output_summary"):
                lines.append(f"Output: {t['output_summary']}")
            elif tst == "running":
                lines.append("Output: Awaiting results.")
            if t.get("error"):
                lines.append(f"Error: {t['error']}")
            body_txt = "\n".join(lines) or "Running..."

            if cid in self._tool_widgets:
                card, hl, bl = self._tool_widgets[cid]
                card.setStyleSheet(
                    f"QFrame {{ background: rgba(6, 18, 28, 220); border: 1px solid #13475E; "
                    f"border-left: 3px solid {tcol}; border-radius: 5px; }}"
                )
                hl.setText(hdr_txt)
                hl.setStyleSheet(
                    f"color: {tcol}; font-family: 'Cascadia Mono', Consolas, monospace; "
                    "font-size: 10.5px; font-weight: 700; border: none; background: transparent;"
                )
                bl.setText(body_txt)
            else:
                card = QFrame(self._tools_box)
                card.setStyleSheet(
                    f"QFrame {{ background: rgba(6, 18, 28, 220); border: 1px solid #13475E; "
                    f"border-left: 3px solid {tcol}; border-radius: 5px; }}"
                )
                tl = QVBoxLayout(card)
                tl.setContentsMargins(8, 6, 8, 6)
                tl.setSpacing(3)
                hl = QLabel(hdr_txt, card)
                hl.setWordWrap(True)
                hl.setStyleSheet(
                    f"color: {tcol}; font-family: 'Cascadia Mono', Consolas, monospace; "
                    "font-size: 10.5px; font-weight: 700; border: none; background: transparent;"
                )
                bl = QLabel(body_txt, card)
                bl.setWordWrap(True)
                bl.setStyleSheet(
                    "color: #DFFCF8; font-family: 'Segoe UI', sans-serif; font-size: 10.5px; border: none; background: transparent;"
                )
                tl.addWidget(hl)
                tl.addWidget(bl)
                self._tools_lay.addWidget(card)
                self._tool_widgets[cid] = (card, hl, bl)

            if self._filter_query:
                match = self._filter_query in f"{hdr_txt} {body_txt}".lower()
                card.setVisible(match)

        for old_id in list(self._tool_widgets.keys()):
            if old_id not in seen_ids:
                c, _, _ = self._tool_widgets.pop(old_id)
                c.deleteLater()

        self.set_copy_text(
            "\n".join(f"[{s.get('status')}] {s.get('title')}" for s in steps)
            + "\n\n"
            + "\n".join(f"{t.get('tool_name')}: {t.get('status')}" for t in tools)
        )

    def apply_search_filter(self, query: str) -> None:
        self._filter_query = (query or "").strip().lower()
        if self._last_task_snapshot:
            self.update_from_task(self._last_task_snapshot)
