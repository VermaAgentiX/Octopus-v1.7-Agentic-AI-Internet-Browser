"""Page 01 — Command Center / Overview."""

from __future__ import annotations

import math
import os
from typing import Callable

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from octopus.ui.console_components import (
    MetricCard,
    ProgressIndicator,
    SectionHeader,
    StatusIndicator,
    make_button,
    make_frame,
    make_label,
)
from octopus.visual.widgets.image_gallery import ImageGalleryWidget


class HoloConsoleCoreWidget(QWidget):
    """Compact live rotating holographic core emblem integrated cleanly into Overview."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(96, 96)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._timer.start(35)

    def _tick(self) -> None:
        if self.isVisible():
            self._phase += 0.04
            self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._timer.stop()
            return
        if enabled and not self._timer.isActive():
            self._timer.start(35)
        elif not enabled and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        grad = QRadialGradient(cx, cy, 44.0)
        grad.setColorAt(0.0, QColor(34, 211, 238, 48))
        grad.setColorAt(0.65, QColor(6, 20, 33, 180))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QRectF(cx - 44, cy - 44, 88, 88))

        for r, deg, spans, col in (
            (37.0, self._phase * 28.0, [95, 75, 90], QColor("#22D3EE")),
            (29.0, -self._phase * 42.0, [110, 80, 75], QColor("#14E8C1")),
        ):
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            painter.setPen(QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            cur = deg
            step = 360.0 / len(spans)
            for sp in spans:
                painter.drawArc(rect, int(cur * 16), int(sp * 16))
                cur += step

        painter.setPen(QPen(QColor("#22D3EE"), 1.2))
        painter.setBrush(QColor(5, 16, 27, 235))
        painter.drawEllipse(QRectF(cx - 18, cy - 18, 36, 36))
        painter.setPen(QColor("#14E8C1"))
        painter.setFont(QFont("Cascadia Mono", 6, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 18, cy - 6, 36, 12), Qt.AlignmentFlag.AlignCenter, "CORE")


class OverviewPage(QScrollArea):
    """Command Center / Overview landing page focused on clarity and immediate actions."""

    def __init__(
        self,
        *,
        on_navigate: Callable[[int], None],
        on_ask_ai: Callable[[str], None],
        on_multi_search: Callable[[str], None],
        on_explore: Callable[[str], None],
        on_voice_search: Callable[[], None],
        on_cancel_task: Callable[[], None],
        on_launch_workspace: Callable[[], None],
        on_spawn_sample: Callable[[str], None],
        on_float_commander: Callable[[], None],
        on_demo: Callable[[], None],
        visual_gallery: ImageGalleryWidget,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._on_ask_ai = on_ask_ai
        self._on_multi_search = on_multi_search
        self._on_explore = on_explore
        self._last_query = ""

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(0, 0, 4, 0)
        root.setSpacing(12)

        # 1. Compact Status Overview Strip
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.card_system = MetricCard("System", "Online", "All services nominal", tone="online", on_click=lambda: on_navigate(6))
        self.card_agent = MetricCard("Agent Link", "Standby", "Ready for query", tone="idle", on_click=lambda: on_navigate(4))
        self.card_mcp = MetricCard("MCP Server", "Offline", "Port 8765", tone="offline", on_click=lambda: on_navigate(5))
        self.card_huds = MetricCard("Active HUDs", "0", "0 floating · 0 docked", tone="accent", on_click=lambda: on_navigate(1))
        self.card_tasks = MetricCard("Running Tasks", "Idle", "No active execution", tone="idle", on_click=lambda: on_navigate(4))
        self.card_browsers = MetricCard("Browser Panes", "0", "0 pinned", tone="idle", on_click=lambda: on_navigate(2))

        for idx, card in enumerate(
            (self.card_system, self.card_agent, self.card_mcp, self.card_huds, self.card_tasks, self.card_browsers)
        ):
            kpi_grid.addWidget(card, 0, idx)
        root.addLayout(kpi_grid)

        # 2. Primary Command Interface
        cmd_card = make_frame("hero")
        cmd_outer = QHBoxLayout(cmd_card)
        cmd_outer.setContentsMargins(18, 16, 18, 16)
        cmd_outer.setSpacing(16)

        self.hero_core = HoloConsoleCoreWidget(cmd_card)
        cmd_outer.addWidget(self.hero_core, 0, Qt.AlignmentFlag.AlignTop)

        cmd_col = QVBoxLayout()
        cmd_col.setSpacing(10)

        head_row = QHBoxLayout()
        head_text = QVBoxLayout()
        head_text.setSpacing(2)
        head_text.addWidget(make_label("Command Center", "pageTitle"))
        head_text.addWidget(
            make_label(
                "Ask J.A.R.V.I.S. a question, project spatial HUDs, or launch a parallel multi-search session.",
                "muted",
                wrap=True,
            )
        )
        head_row.addLayout(head_text, 1)
        self.status_badge = StatusIndicator("Ready", "online")
        head_row.addWidget(self.status_badge, 0, Qt.AlignmentFlag.AlignTop)
        cmd_col.addLayout(head_row)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Ask J.A.R.V.I.S. anything or enter a search topic...")
        self.command_input.setMinimumHeight(38)
        self.command_input.returnPressed.connect(self._submit_ask)
        input_row.addWidget(self.command_input, 1)

        self.btn_submit = make_button("Ask J.A.R.V.I.S.", "primary", icon="spark", icon_color="#22D3EE")
        self.btn_submit.setMinimumHeight(38)
        self.btn_submit.clicked.connect(self._submit_ask)
        input_row.addWidget(self.btn_submit)

        self.btn_voice = make_button("Voice", "accent", icon="mic")
        self.btn_voice.setMinimumHeight(38)
        self.btn_voice.clicked.connect(on_voice_search)
        input_row.addWidget(self.btn_voice)

        self.btn_multisearch = make_button("Multi-Search", "accent", icon="globe")
        self.btn_multisearch.setMinimumHeight(38)
        self.btn_multisearch.clicked.connect(self._submit_search)
        input_row.addWidget(self.btn_multisearch)

        self.btn_cancel = make_button("Cancel", "danger", icon="stop", icon_color="#EF4444")
        self.btn_cancel.setMinimumHeight(38)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(on_cancel_task)
        input_row.addWidget(self.btn_cancel)
        cmd_col.addLayout(input_row)

        # Follow-up & starter prompts
        follow_row = QHBoxLayout()
        follow_row.setSpacing(6)
        follow_row.addWidget(make_label("Quick Prompts:", "muted"))
        for label, prompt in (
            ("Architecture Brief", "Explain the Octopus FastMCP architecture"),
            ("GPU Comparison", "Compare RTX 4060 vs RX 7600 for local AI"),
            ("DC Motor Concept", "What is a DC motor and how does it work?"),
        ):
            chip = make_button(label, "chipFilter")
            chip.clicked.connect(lambda _c=False, p=prompt: self._run_quick_prompt(p))
            follow_row.addWidget(chip)

        self.btn_followup = make_button("Ask Follow-Up", "chipFilter", icon="spark")
        self.btn_followup.setVisible(False)
        self.btn_followup.clicked.connect(self._prepare_followup)
        follow_row.addWidget(self.btn_followup)
        follow_row.addStretch(1)
        cmd_col.addLayout(follow_row)

        self.lbl_reply_preview = make_label("", "secondary", wrap=True)
        self.lbl_reply_preview.setVisible(False)
        cmd_col.addWidget(self.lbl_reply_preview)

        cmd_outer.addLayout(cmd_col, 1)
        root.addWidget(cmd_card)

        # 3. Secondary Two-Column Area: Active Operations | Quick Actions & Recent Activity
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        # Left: Active Operations
        ops_card = make_frame("card")
        ops_lay = QVBoxLayout(ops_card)
        ops_lay.setContentsMargins(16, 14, 16, 14)
        ops_lay.setSpacing(10)

        ops_head = SectionHeader("Active Operations", subtitle="Live task execution, active tools, and latest findings")
        btn_open_ao = make_button("Open AgentOps", "accent", icon="agent")
        btn_open_ao.setProperty("nexusBtn", "pill")
        btn_open_ao.clicked.connect(lambda: on_navigate(4))
        ops_head.add_action(btn_open_ao)
        ops_lay.addWidget(ops_head)

        self.lbl_op_task = make_label("No active task running", "sectionTitle", wrap=True)
        self.lbl_op_meta = make_label("Submit a prompt above or connect an external MCP agent.", "muted", wrap=True)
        ops_lay.addWidget(self.lbl_op_task)
        ops_lay.addWidget(self.lbl_op_meta)

        self.op_progress = ProgressIndicator()
        self.op_progress.set_progress("Idle", 0)
        ops_lay.addWidget(self.op_progress)

        ops_lay.addWidget(make_label("Active Tools & Latest Findings", "tag"))
        self.op_items_list = QListWidget()
        self.op_items_list.setMinimumHeight(140)
        self.op_items_list.addItem("Ready — tool invocations and verified findings will appear here during execution.")
        ops_lay.addWidget(self.op_items_list, 1)
        mid_row.addWidget(ops_card, 1)

        # Right: Quick Actions + Recent Activity
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        qa_card = make_frame("card")
        qa_lay = QVBoxLayout(qa_card)
        qa_lay.setContentsMargins(16, 14, 16, 14)
        qa_lay.setSpacing(10)
        qa_lay.addWidget(SectionHeader("Quick Actions", subtitle="Launch workflows and spatial tools"))

        qa_grid = QGridLayout()
        qa_grid.setSpacing(8)
        actions = [
            ("Launch Multi-Search", "globe", on_launch_workspace, "primary"),
            ("Create Info HUD", "overview", lambda: on_spawn_sample("information"), "accent"),
            ("Create Knowledge Graph", "agent", lambda: on_spawn_sample("knowledge_graph"), "accent"),
            ("Open Research", "history", lambda: on_navigate(3), "accent"),
            ("Open HUD Manager", "viz", lambda: on_navigate(1), "accent"),
            ("Float Commander Bar", "console", on_float_commander, "accent"),
        ]
        for idx, (lbl, icon, fn, kind) in enumerate(actions):
            b = make_button(lbl, kind, icon=icon)
            b.clicked.connect(fn)
            qa_grid.addWidget(b, idx // 2, idx % 2)
        qa_lay.addLayout(qa_grid)

        demo_row = QHBoxLayout()
        b_demo = make_button("Launch Demo Showcase", "success", icon="play", icon_color="#14E8C1")
        b_demo.clicked.connect(on_demo)
        b_explore = make_button("Google Explore", "accent", icon="compass")
        b_explore.clicked.connect(self._submit_explore)
        demo_row.addWidget(b_demo)
        demo_row.addWidget(b_explore)
        qa_lay.addLayout(demo_row)
        right_col.addWidget(qa_card)

        rec_card = make_frame("card")
        rec_lay = QVBoxLayout(rec_card)
        rec_lay.setContentsMargins(16, 14, 16, 14)
        rec_lay.setSpacing(8)
        rec_head = SectionHeader("Recent Activity", subtitle="Latest requests, completions, and system events")
        rec_lay.addWidget(rec_head)

        self.recent_list = QListWidget()
        self.recent_list.setMinimumHeight(130)
        rec_lay.addWidget(self.recent_list, 1)
        right_col.addWidget(rec_card, 1)

        mid_row.addLayout(right_col, 1)
        root.addLayout(mid_row, 1)

        # Optional intelligent visual gallery (auto-hidden when empty)
        self.visual_gallery = visual_gallery
        root.addWidget(self.visual_gallery)

        self.setWidget(container)

    def _submit_ask(self) -> None:
        q = self.command_input.text().strip()
        if not q:
            self.command_input.setFocus()
            return
        self._last_query = q
        self.btn_followup.setVisible(True)
        self._on_ask_ai(q)

    def _submit_search(self) -> None:
        q = self.command_input.text().strip()
        if q:
            self._last_query = q
            self._on_multi_search(q)
        else:
            self.command_input.setFocus()

    def _submit_explore(self) -> None:
        q = self.command_input.text().strip()
        if q:
            self._last_query = q
            self._on_explore(q)
        else:
            self.command_input.setFocus()

    def _run_quick_prompt(self, prompt: str) -> None:
        self.command_input.setText(prompt)
        self._submit_ask()

    def _prepare_followup(self) -> None:
        if self._last_query:
            self.command_input.setText(f"Follow up on '{self._last_query}': ")
        self.command_input.setFocus()

    def update_overview_metrics(
        self,
        *,
        mcp_running: bool,
        mcp_port: int,
        mcp_calls: int,
        agent_active: bool,
        viz_total: int,
        viz_floating: int,
        viz_docked: int,
        browser_total: int,
        browser_frozen: int,
        active_task_label: str,
        task_running: bool,
    ) -> None:
        self.card_mcp.set_data(
            "Online" if mcp_running else "Offline",
            f":{mcp_port} · {mcp_calls} calls",
            tone="online" if mcp_running else "danger",
        )
        self.card_agent.set_data(
            "Connected" if agent_active else "Standby",
            "Active telemetry" if agent_active else "Local / MCP ready",
            tone="online" if agent_active else "idle",
        )
        self.card_huds.set_data(
            str(viz_total),
            f"{viz_floating} floating · {viz_docked} docked",
            tone="accent" if viz_total > 0 else "idle",
        )
        self.card_tasks.set_data(
            "Running" if task_running else "Idle",
            active_task_label,
            tone="accent" if task_running else "idle",
        )
        self.card_browsers.set_data(
            str(browser_total),
            f"{browser_frozen} pinned",
            tone="accent" if browser_total > 0 else "idle",
        )
        self.btn_cancel.setEnabled(task_running)

    def update_active_operation(self, task: dict) -> None:
        tid = str(task.get("task_id") or "")
        status = str(task.get("status") or "idle").lower()
        stage = str(task.get("stage") or status).capitalize()
        intent = task.get("intent") or {}
        req = str(task.get("user_request") or intent.get("interpreted_intent") or tid or "Active Task")
        progress = int(task.get("progress_percent") or (100 if status == "completed" else 35))

        self.lbl_op_task.setText(f"{req} ({tid})")
        tools = task.get("tool_calls") or []
        finds = task.get("findings") or []
        self.lbl_op_meta.setText(
            f"State: {status.upper()} · Stage: {stage} · Tools: {len(tools)} · Findings: {len(finds)}"
        )
        self.op_progress.set_progress(stage, progress)
        self.btn_cancel.setEnabled(status in {"running", "active", "queued", "started"})
        self.status_badge.set_status("running" if self.btn_cancel.isEnabled() else "online", stage)

        self.op_items_list.clear()
        for tc in tools[-5:]:
            self.op_items_list.addItem(f"[Tool · {tc.get('status', 'running')}] {tc.get('tool_name', '')}")
        for fn in finds[-5:]:
            self.op_items_list.addItem(f"[{fn.get('verification_status', 'INFO')}] {fn.get('title', '')}")
        if self.op_items_list.count() == 0:
            self.op_items_list.addItem(f"Task {tid} is {status}.")

    def set_reply_preview(self, text: str) -> None:
        cleaned = (text or "").strip()
        if cleaned:
            snippet = cleaned[:260] + ("..." if len(cleaned) > 260 else "")
            self.lbl_reply_preview.setText(snippet)
            self.lbl_reply_preview.setVisible(True)

    def push_recent_activity(self, ts: str, tag: str, message: str) -> None:
        self.recent_list.insertItem(0, f"[{ts}] {tag}: {message}")
        while self.recent_list.count() > 25:
            self.recent_list.takeItem(self.recent_list.count() - 1)
