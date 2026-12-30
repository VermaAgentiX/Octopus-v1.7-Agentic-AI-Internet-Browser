"""Page 05 — AgentOps / Live Agent Intelligence Cockpit."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from octopus.hud.neural_graph_hud import _NeuralGraphCanvas
from octopus.ui.console_components import (
    EmptyStateWidget,
    MetricCard,
    ProgressIndicator,
    SearchField,
    SectionHeader,
    SplitPane,
    WorkspaceHeader,
    make_button,
    make_frame,
    make_label,
)


class AgentOpsPage(QWidget):
    """Professional AI Agent Observability Dashboard with flexible split panes."""

    def __init__(
        self,
        *,
        presentation_mode: str,
        on_toggle_pause: Callable[[bool], None],
        on_cancel_task: Callable[[], None],
        on_open_intel_hud: Callable[[str], None],
        on_open_mcp: Callable[[], None],
        on_run_test_task: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._presentation_mode = presentation_mode
        self._terminal_entries: list[dict[str, Any]] = []
        self._popout_dialogs: list[QDialog] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Header
        self.header = WorkspaceHeader(
            "AgentOps",
            "Live agent intent, structured execution plan, orchestration graph, tool activity, findings, and execution logs.",
            badge=f"Mode: {presentation_mode.title()}",
        )
        self.btn_pause = make_button("Pause UI", "accent", icon="stop")
        self.btn_pause.setCheckable(True)
        self.btn_pause.toggled.connect(self._on_pause_toggled)
        self.header.add_action(self.btn_pause)

        self.btn_cancel = make_button("Stop Task", "danger", icon="stop", icon_color="#EF4444")
        self.btn_cancel.clicked.connect(on_cancel_task)
        self.header.add_action(self.btn_cancel)

        btn_float = make_button("Float HUDs", "accent", icon="viz")
        hud_menu = QMenu(btn_float)
        for cat, label in (
            ("intent", "Open Intent HUD"),
            ("execution", "Open Execution Plan HUD"),
            ("context", "Open Context Explorer"),
            ("neural_graph", "Open Neural Graph HUD"),
            ("terminal", "Open Terminal HUD"),
            ("agent_performance", "Open Performance HUD"),
        ):
            hud_menu.addAction(label, lambda _c=False, c=cat: on_open_intel_hud(c))
        btn_float.setMenu(hud_menu)
        self.header.add_action(btn_float)

        b_pop = make_button("Pop Out Graph", "ghost")
        b_pop.clicked.connect(self._pop_out_graph)
        self.header.add_action(b_pop)
        lay.addWidget(self.header)

        # Status Header Row
        stat_row = QHBoxLayout()
        stat_row.setSpacing(8)
        self.card_conn = MetricCard("Agent Connection", "Standby", "Waiting for events", tone="idle")
        self.card_task = MetricCard("Current Task", "Idle", "No active task", tone="idle")
        self.card_tools = MetricCard("Tool Calls", "0", "0 ok · 0 fail", tone="accent")
        self.card_findings = MetricCard("Findings & Context", "0 / 0", "Verified & active", tone="accent")
        for c in (self.card_conn, self.card_task, self.card_tools, self.card_findings):
            stat_row.addWidget(c, 1)
        lay.addLayout(stat_row)

        # Compatibility labels preserved for tests & quick telemetry summary
        summary_strip = make_frame("subtleCard")
        sl = QHBoxLayout(summary_strip)
        sl.setContentsMargins(12, 7, 12, 7)
        sl.setSpacing(14)
        self.lbl_task = make_label("TASK: STANDBY", "online")
        self.lbl_stage = make_label(f"STAGE: IDLE · MODE: {presentation_mode.upper()}", "muted")
        self.lbl_metrics = make_label("TOOLS: 0 (0 ok · 0 fail) · FINDINGS: 0 · CONTEXT: 0", "muted")
        self.lbl_servers = make_label("MCP SERVERS: octopus (:8765)", "accent")
        sl.addWidget(self.lbl_task, 1)
        sl.addWidget(self.lbl_stage)
        sl.addWidget(self.lbl_metrics)
        sl.addWidget(self.lbl_servers)
        lay.addWidget(summary_strip)

        # Stack: Empty/Idle vs Active Observability Split Workspace
        self.body_stack = QStackedWidget()

        self.empty_state = EmptyStateWidget(
            "Waiting for agent connection",
            "Connect an MCP client or ask J.A.R.V.I.S. a question from the Command Center. Live intent, execution plans, tool calls, findings, and logs will stream here automatically.",
            icon="agent",
        )
        b_mcp = make_button("View MCP Setup", "primary", icon="mcp")
        b_mcp.clicked.connect(on_open_mcp)
        b_test = make_button("Run Diagnostic Task", "accent", icon="play")
        b_test.clicked.connect(on_run_test_task)
        b_show_live = make_button("Inspect Empty Workspace", "ghost")
        b_show_live.clicked.connect(lambda: self.body_stack.setCurrentIndex(1))
        self.empty_state.add_action(b_mcp)
        self.empty_state.add_action(b_test)
        self.empty_state.add_action(b_show_live)
        self.body_stack.addWidget(self.empty_state)

        # Flexible Resizable Split-Pane Observability Cockpit
        outer_split = SplitPane(Qt.Orientation.Horizontal)

        # Left Column Splitter: Intent & Plan (top) + Live Tool Activity (bottom)
        left_split = SplitPane(Qt.Orientation.Vertical)

        intent_card = make_frame("card")
        il = QVBoxLayout(intent_card)
        il.setContentsMargins(12, 10, 12, 10)
        il.setSpacing(6)
        il.addWidget(SectionHeader("Intent & Execution Plan"))
        self.intent_box = make_label("Intent: Awaiting live agent task...", "secondary", wrap=True)
        il.addWidget(self.intent_box)
        self.progress = ProgressIndicator()
        il.addWidget(self.progress)

        self.plan_table = QTableWidget(0, 3)
        self.plan_table.setHorizontalHeaderLabels(["STEP", "STATE", "TIME / NOTE"])
        self.plan_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.plan_table.setAlternatingRowColors(True)
        self.plan_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        il.addWidget(self.plan_table, 1)
        left_split.addWidget(intent_card)

        tools_card = make_frame("card")
        tl = QVBoxLayout(tools_card)
        tl.setContentsMargins(12, 10, 12, 10)
        tl.setSpacing(6)
        tl.addWidget(SectionHeader("Live Tool Activity"))
        self.tools_table = QTableWidget(0, 4)
        self.tools_table.setHorizontalHeaderLabels(["TOOL", "STATE", "DURATION", "RESULT / SUMMARY"])
        self.tools_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tools_table.setAlternatingRowColors(True)
        self.tools_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tl.addWidget(self.tools_table, 1)
        left_split.addWidget(tools_card)
        left_split.setSizes([280, 260])

        # Center/Right Splitter: Execution Graph (top) + Tabs(Findings, Context, Execution Terminal) (bottom)
        right_split = SplitPane(Qt.Orientation.Vertical)

        graph_card = make_frame("card")
        gl = QVBoxLayout(graph_card)
        gl.setContentsMargins(12, 10, 12, 10)
        gl.setSpacing(6)
        gh = SectionHeader("Execution Graph", subtitle="Click any node to inspect live execution state")
        b_fit = make_button("Fit Graph", "accent")
        b_fit.setProperty("nexusBtn", "pill")
        gh.add_action(b_fit)
        gl.addWidget(gh)

        self.graph_canvas = _NeuralGraphCanvas(graph_card)
        b_fit.clicked.connect(self.graph_canvas.fit_to_view)
        gl.addWidget(self.graph_canvas, 1)

        self.node_detail = make_label("Select a graph node to inspect its details.", "muted", wrap=True)
        gl.addWidget(self.node_detail)
        right_split.addWidget(graph_card)

        # Bottom Tabs: Findings | Context | Execution Terminal
        bottom_tabs = QTabWidget()

        # Findings Tab
        f_tab = QWidget()
        fl = QVBoxLayout(f_tab)
        fl.setContentsMargins(6, 6, 6, 6)
        self.findings_list = QListWidget()
        fl.addWidget(self.findings_list, 1)
        bottom_tabs.addTab(f_tab, "Findings && Context")

        # Structured Context Tab
        c_tab = QWidget()
        cl = QVBoxLayout(c_tab)
        cl.setContentsMargins(6, 6, 6, 6)
        self.context_table = QTableWidget(0, 4)
        self.context_table.setHorizontalHeaderLabels(["CONTEXT ITEM", "SOURCE", "RELEVANCE", "STATUS"])
        self.context_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.context_table.setAlternatingRowColors(True)
        self.context_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        cl.addWidget(self.context_table, 1)
        bottom_tabs.addTab(c_tab, "Selected Context")

        # Execution Terminal Tab
        term_tab = QWidget()
        tml = QVBoxLayout(term_tab)
        tml.setContentsMargins(6, 6, 6, 6)
        tml.setSpacing(6)
        tbar = QHBoxLayout()
        self._term_search = SearchField("Filter execution logs...")
        self._term_search.text_changed.connect(lambda _t: self._rerender_terminal())
        self._term_level = QComboBox()
        self._term_level.addItems(["ALL", "INFO", "WARN", "ERROR"])
        self._term_level.currentIndexChanged.connect(lambda _i: self._rerender_terminal())
        b_copy = make_button("Copy", "accent", icon="copy")
        b_copy.setProperty("nexusBtn", "pill")
        b_copy.clicked.connect(self._copy_terminal)
        b_clr = make_button("Clear", "ghost", icon="clear")
        b_clr.setProperty("nexusBtn", "pill")
        b_clr.clicked.connect(self._clear_terminal)
        tbar.addWidget(self._term_search, 1)
        tbar.addWidget(self._term_level)
        tbar.addWidget(b_copy)
        tbar.addWidget(b_clr)
        tml.addLayout(tbar)

        self.terminal = QPlainTextEdit()
        self.terminal.setProperty("nexusMono", "true")
        self.terminal.setReadOnly(True)
        self.terminal.setMaximumBlockCount(400)
        tml.addWidget(self.terminal, 1)
        bottom_tabs.addTab(term_tab, "Execution Terminal")

        right_split.addWidget(bottom_tabs)
        right_split.setSizes([310, 260])

        outer_split.addWidget(left_split)
        outer_split.addWidget(right_split)
        outer_split.setSizes([460, 620])
        self.body_stack.addWidget(outer_split)

        lay.addWidget(self.body_stack, 1)
        self._on_pause_cb = on_toggle_pause

    def _on_pause_toggled(self, paused: bool) -> None:
        self.btn_pause.setText("Resume UI" if paused else "Pause UI")
        self._on_pause_cb(paused)

    def set_presentation_mode(self, mode: str) -> None:
        self._presentation_mode = mode
        self.header.set_badge(f"Mode: {mode.title()}")
        cur = self.lbl_stage.text().split("·")[0].strip()
        self.lbl_stage.setText(f"{cur} · MODE: {mode.upper()}")

    def update_connection_hint(self, *, agent_active: bool, mcp_running: bool) -> None:
        if agent_active:
            self.card_conn.set_data("Connected", "Receiving agent telemetry", tone="online")
            self.empty_state.set_content(
                "Agent connected and idle",
                "Execution intent, plan steps, tool activity, verified findings, and logs will appear here when a task runs.",
            )
        elif mcp_running:
            self.card_conn.set_data("Standby", "MCP server listening", tone="accent")
            self.empty_state.set_content(
                "Waiting for agent connection",
                "Start a query in the Command Center or connect your AI client to the local FastMCP server.",
            )
        else:
            self.card_conn.set_data("Offline", "MCP server stopped", tone="danger")

    def on_task_updated(self, task_id: str, task: dict) -> None:
        self.body_stack.setCurrentIndex(1)
        status = str(task.get("status") or "running").upper()
        stage = str(task.get("stage") or "running").upper()
        mode = self._presentation_mode.upper()

        self.lbl_task.setText(f"TASK: {task_id} [{status}]")
        self.lbl_stage.setText(f"STAGE: {stage} · MODE: {mode}")

        tools = task.get("tool_calls") or []
        ctx = [c for c in (task.get("context_items") or []) if c.get("active", True)]
        finds = task.get("findings") or []
        ok_cnt = int(task.get("tool_success_count", 0))
        fail_cnt = int(task.get("tool_failure_count", 0))

        self.lbl_metrics.setText(
            f"TOOLS: {len(tools)} ({ok_cnt} ok · {fail_cnt} fail) · FINDINGS: {len(finds)} · ACTIVE CONTEXT: {len(ctx)}"
        )
        srvs = ", ".join(task.get("connected_servers") or ["octopus"])
        self.lbl_servers.setText(f"MCP SERVERS: {srvs}")

        self.card_conn.set_data("Connected", srvs, tone="online")
        self.card_task.set_data(
            status.title(),
            f"{task_id} · {stage.title()}",
            tone="accent" if status in {"RUNNING", "ACTIVE"} else ("danger" if status == "FAILED" else "online"),
        )
        self.card_tools.set_data(str(len(tools)), f"{ok_cnt} ok · {fail_cnt} fail", tone="accent")
        self.card_findings.set_data(f"{len(finds)} / {len(ctx)}", "Findings / Context", tone="online")

        pct = int(task.get("progress_percent") or (100 if status == "COMPLETED" else 40))
        self.progress.set_progress(f"{stage.title()} ({status.title()})", pct)

        intent = task.get("intent") or {}
        if intent:
            self.intent_box.setText(
                f"[{str(intent.get('category', '')).upper()}] {intent.get('interpreted_intent', '')} — "
                f"Objective: {intent.get('main_objective', '')}"
            )

        # Execution Plan Steps
        steps = task.get("plan_steps") or task.get("execution_plan") or task.get("steps") or []
        self.plan_table.setRowCount(len(steps))
        for idx, st in enumerate(steps):
            title = str(st.get("title") or st.get("step_id") or f"Step {idx + 1}")
            st_status = str(st.get("status") or "pending").title()
            note = str(st.get("error") or st.get("completed_at") or st.get("started_at") or st.get("detail") or "")
            self.plan_table.setItem(idx, 0, QTableWidgetItem(title))
            self.plan_table.setItem(idx, 1, QTableWidgetItem(st_status))
            self.plan_table.setItem(idx, 2, QTableWidgetItem(note))

        # Tool Calls
        self.tools_table.setRowCount(len(tools))
        for idx, tc in enumerate(tools):
            dur = tc.get("duration_ms")
            dur_str = f"{float(dur):.0f} ms" if dur is not None else "—"
            summary = str(tc.get("error") or tc.get("output_summary") or tc.get("input_summary") or "")
            self.tools_table.setItem(idx, 0, QTableWidgetItem(str(tc.get("tool_name") or "")))
            self.tools_table.setItem(idx, 1, QTableWidgetItem(str(tc.get("status") or "").title()))
            self.tools_table.setItem(idx, 2, QTableWidgetItem(dur_str))
            self.tools_table.setItem(idx, 3, QTableWidgetItem(summary))

        # Findings List (compatible with tests) + Context Table
        self.findings_list.clear()
        for f in finds[-12:]:
            conf = f.get("confidence")
            conf_txt = f" ({int(float(conf) * 100)}%)" if conf is not None else ""
            src = f" · {f.get('source')}" if f.get("source") else ""
            self.findings_list.addItem(f"[{f.get('verification_status')}] {f.get('title')}{conf_txt}{src}")
        for c in ctx[-8:]:
            self.findings_list.addItem(f"[CTX:{c.get('source_type')}] {c.get('source_name')}")

        all_ctx = task.get("context_items") or []
        self.context_table.setRowCount(len(all_ctx))
        for idx, c in enumerate(all_ctx):
            self.context_table.setItem(idx, 0, QTableWidgetItem(str(c.get("source_name") or "")))
            self.context_table.setItem(idx, 1, QTableWidgetItem(str(c.get("source_type") or "")))
            self.context_table.setItem(idx, 2, QTableWidgetItem(str(c.get("relevance") or "")))
            self.context_table.setItem(
                idx, 3, QTableWidgetItem("Active" if c.get("active", True) else "Inactive")
            )

    def on_terminal_entry(self, entry: dict) -> None:
        self._terminal_entries.append(entry)
        if len(self._terminal_entries) > 400:
            self._terminal_entries = self._terminal_entries[-400:]
        if self._matches_terminal_filter(entry):
            self.terminal.appendPlainText(self._format_terminal(entry))

    def _matches_terminal_filter(self, entry: dict) -> bool:
        lvl = self._term_level.currentText()
        elvl = str(entry.get("level") or "INFO").upper()
        if lvl != "ALL" and elvl != lvl:
            return False
        needle = self._term_search.text().strip().lower()
        if needle:
            hay = f"{elvl} {entry.get('message', '')} {entry.get('source', '')}".lower()
            if needle not in hay:
                return False
        return True

    @staticmethod
    def _format_terminal(entry: dict) -> str:
        ts = entry.get("timestamp", "")
        lvl = str(entry.get("level", "INFO"))
        msg = entry.get("message", "")
        return f"{ts}  {lvl:<7} {msg}"

    def _rerender_terminal(self) -> None:
        self.terminal.clear()
        for entry in self._terminal_entries:
            if self._matches_terminal_filter(entry):
                self.terminal.appendPlainText(self._format_terminal(entry))

    def _copy_terminal(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.terminal.toPlainText())

    def _clear_terminal(self) -> None:
        self._terminal_entries.clear()
        self.terminal.clear()

    def on_graph_updated(self, graph: dict) -> None:
        self.body_stack.setCurrentIndex(1)
        self.graph_canvas.set_graph(
            graph.get("nodes") or [],
            graph.get("edges") or [],
            on_select=lambda n: self.node_detail.setText(
                f"{n.get('label')} [{str(n.get('status', '')).upper()}]: {n.get('detail', '')}"
            ),
        )

    def _pop_out_graph(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("OCTOPUS // Execution Graph Inspector")
        dlg.resize(720, 520)
        lay = QVBoxLayout(dlg)
        canvas = _NeuralGraphCanvas(dlg)
        canvas.set_graph(self.graph_canvas._nodes, self.graph_canvas._edges)
        lay.addWidget(canvas, 1)
        self._popout_dialogs.append(dlg)
        dlg.show()
