"""Tests for Antigravity CLI (`agy`) integration into Octopus bottom search bar and orchestrator."""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.config import OctopusConfig
from octopus.core.agent_orchestrator import AgentOrchestrator
from octopus.core.layout_engine import LayoutEngine
from octopus.core.models import AgentSettings
from octopus.core.storage import StateStore
from octopus.core.viz_manager import VisualizationManager
from octopus.core.workspace_manager import WorkspaceManager
from octopus.providers.antigravity import (
    AntigravityAgentController,
    AntigravityAuthManager,
    AntigravityCliManager,
    AntigravityModelManager,
    CliResult,
    is_valid_model_id,
    parse_login_status_output,
    parse_models_output,
    parse_ndjson_line,
    resolve_model_selection,
)
from octopus.ui.commander_window import CommanderWindow


def _pump_qt(seconds: float = 0.05) -> None:
    app = QApplication.instance()
    if app is None:
        return
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


class _FakeCli(AntigravityCliManager):
    """Deterministic fake CLI manager for testing auth, models, and command arguments without shell."""

    def __init__(self, *, installed: bool = True, signed_in: bool = True, account: str = "dev@example.com") -> None:
        super().__init__()
        self._installed = installed
        self.signed_in = signed_in
        self.account = account
        self.commands_run: list[list[str]] = []
        self.models_stdout = (
            "Fetching available models...\n"
            "gemini-helium-high\tGemini Helium (High)\n"
            "gemini-helium-xhigh\tGemini Helium (XHigh)\n"
            "gemini-helium-medium\tGemini Helium (Medium)\n"
            "gemini-helium-low\tGemini Helium (Low)\n"
            "gemini-4-hydrogen-high\tGemini Hydrogen (High)\n"
            "gemini-4-hydrogen-medium\tGemini Hydrogen (Medium)\n"
            "custom-next-medium\tCustom Next (Medium)\n"
        )
        self.popen_script: list[str] = []
        self.popen_stderr: list[str] = []
        self.popen_returncode: int = 0
        self.popen_args_seen: list[list[str]] = []
        self.popen_delay_per_line: float = 0.0

    def find_executable(self) -> str | None:
        return r"C:\Fake\agy.exe" if self._installed else None

    def is_installed(self) -> bool:
        return self._installed

    def run_command(self, args, *, timeout: float = 30.0, cwd=None) -> CliResult:
        cmd = [str(a) for a in args]
        self.commands_run.append(cmd)
        if not self._installed:
            return CliResult(returncode=-1, stdout="", stderr="", error="Not found")
        if cmd == ["login", "--status"]:
            if self.signed_in:
                return CliResult(0, f"Signed in as {self.account} (Google OAuth).\n", "")
            return CliResult(1, "Not signed in.\n", "")
        if cmd == ["login"]:
            self.signed_in = True
            return CliResult(0, f"Signed in as {self.account}.\n", "")
        if cmd == ["logout"]:
            self.signed_in = False
            return CliResult(0, "Signed out.\n", "")
        if cmd == ["models"]:
            return CliResult(0, self.models_stdout, "")
        return CliResult(0, "", "")

    def popen_command(self, args, *, cwd=None):
        cmd = [str(a) for a in args]
        self.popen_args_seen.append(cmd)
        delay = self.popen_delay_per_line
        lines = list(self.popen_script)
        err_lines = list(self.popen_stderr)
        rc = self.popen_returncode

        class _Stream:
            def __init__(self, items, sleep_s=0.0):
                self._items = iter(items)
                self._sleep = sleep_s

            def __iter__(self):
                return self

            def __next__(self):
                item = next(self._items)
                if self._sleep > 0:
                    time.sleep(self._sleep)
                return item

        class _FakeProc:
            def __init__(self):
                self._terminated = False
                self.stdout = _Stream(lines, delay)
                self.stderr = _Stream(err_lines, 0.0)

            def poll(self):
                return -15 if self._terminated else None

            def terminate(self):
                self._terminated = True

            def kill(self):
                self._terminated = True

            def wait(self, timeout=None):
                return -15 if self._terminated else rc

        return _FakeProc()


def test_cli_detection_and_missing_handling() -> None:
    # Real system detection should return either valid path or None cleanly without crashing
    real_cli = AntigravityCliManager()
    exe = real_cli.find_executable()
    if exe is not None:
        assert os.path.isfile(exe)

    missing_cli = AntigravityCliManager(explicit_path=r"C:\Does\Not\Exist\agy.exe")
    # Force explicit-only path check by bypassing PATH/standard locations via subclass
    fake_missing = _FakeCli(installed=False)
    assert not fake_missing.is_installed()
    res = fake_missing.run_command(["login", "--status"])
    assert not res.ok
    assert res.error


def test_auth_parsing_login_and_logout_flows() -> None:
    signed = parse_login_status_output(0, "Signed in as sv639679@gmail.com (Google OAuth).\n", "")
    assert signed.authenticated is True
    assert signed.account == "sv639679@gmail.com"
    assert signed.auth_method == "Google OAuth"

    signed_out = parse_login_status_output(1, "", "")
    assert signed_out.authenticated is False

    # Already signed in -> login_async does NOT launch another `agy login`
    cli = _FakeCli(installed=True, signed_in=True, account="alice@gmail.com")
    auth = AntigravityAuthManager(cli)
    done: list[tuple[bool, str]] = []
    auth.login_finished.connect(lambda ok, msg: done.append((ok, msg)))
    auth.login_async()
    deadline = time.monotonic() + 2.0
    while not done and time.monotonic() < deadline:
        _pump_qt(0.02)
    assert done and done[0][0] is True
    assert ["login"] not in cli.commands_run

    # Signed out -> login_async launches `agy login`, then refreshes status
    cli.signed_in = False
    done.clear()
    auth.login_async()
    deadline = time.monotonic() + 2.0
    while not done and time.monotonic() < deadline:
        _pump_qt(0.02)
    assert done and done[0][0] is True
    assert ["login"] in cli.commands_run
    assert auth.current_status.authenticated is True
    assert auth.current_status.account == "alice@gmail.com"

    # Disconnect -> runs `agy logout` and clears authenticated state
    logout_done: list[tuple[bool, str]] = []
    auth.logout_finished.connect(lambda ok, msg: logout_done.append((ok, msg)))
    auth.logout_async()
    deadline = time.monotonic() + 2.0
    while not logout_done and time.monotonic() < deadline:
        _pump_qt(0.02)
    assert logout_done and logout_done[0][0] is True
    assert ["logout"] in cli.commands_run
    assert auth.current_status.authenticated is False


def test_dynamic_model_discovery_default_medium_and_validation() -> None:
    cli = _FakeCli(installed=True)
    mgr = AntigravityModelManager(cli)
    models, from_cli, notice = mgr.discover_sync()
    assert from_cli is True
    assert notice == ""
    ids = [m.model_id for m in models]
    assert "custom-next-medium" in ids
    assert "gemini-helium-medium" in ids

    # Default to medium when no prior selection exists
    chosen, warn = resolve_model_selection(models, "")
    assert chosen == "gemini-helium-medium"
    assert warn == ""

    # Unavailable saved model falls back gracefully with notice
    chosen2, warn2 = resolve_model_selection(models, "retired-model-v0")
    assert chosen2 == "gemini-helium-medium"
    assert "unavailable" in warn2.lower()

    # Model validation blocks injection / whitespace
    assert is_valid_model_id("gemini-helium-medium") is True
    assert is_valid_model_id("bad model; rm -rf") is False
    assert is_valid_model_id("") is False

    # Parses tab-free or unusual CLI output safely
    parsed = parse_models_output("Fetching available models...\nalpha-model-medium\tAlpha (Medium)\n")
    assert len(parsed) == 1
    assert parsed[0].model_id == "alpha-model-medium"
    assert parsed[0].display_name == "Alpha (Medium)"


def test_ndjson_stream_parsing_distinguishes_tools_and_text() -> None:
    # Ordinary assistant text mentioning "call_mcp_tool" must NOT become a tool event
    ev_text = parse_ndjson_line(
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-1",
                    "step_index": 2,
                    "state": "ACTIVE",
                    "step_type": "agent_response",
                    "text_delta": "You can use call_mcp_tool show_chart.",
                },
            }
        )
    )
    assert ev_text is not None
    assert ev_text.kind == "text_delta"

    # Real structured tool execution + error events
    ev_tool_start = parse_ndjson_line(
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-1",
                    "step_index": 3,
                    "state": "ACTIVE",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {
                        "name": "call_mcp_tool",
                        "parameters": {"ServerName": "octopus", "ToolName": "show_chart"},
                    },
                },
            }
        )
    )
    assert ev_tool_start is not None
    assert ev_tool_start.kind == "tool_start"

    ev_tool_err = parse_ndjson_line(
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-1",
                    "step_index": 3,
                    "state": "ERROR",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {
                        "name": "call_mcp_tool",
                        "parameters": {"ServerName": "octopus", "ToolName": "show_chart"},
                        "error": {"type": "TOOL_ERROR", "message": "Permission denied for tool show_chart"},
                    },
                },
            }
        )
    )
    assert ev_tool_err is not None
    assert ev_tool_err.kind == "tool_error"
    assert ev_tool_err.permission_denied is True


def test_bottom_searchbar_end_to_end_streaming_mcp_tools_and_continuation(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OCTOPUS_SKIP_AUTO_CLI_PROBE", "1")
    store = StateStore(db_path=tmp_path / "agy_ui.db")
    cfg = OctopusConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()

    presented: list[dict] = []
    bridge.register_handler("viz.present", lambda d: (presented.append(d) or {"ok": True}))
    bridge.register_handler("voice.task_complete", lambda d: {"ok": True})
    bridge.register_handler("app.notify", lambda d: {"ok": True})

    cli = _FakeCli(installed=True, signed_in=True, account="jarvis.user@gmail.com")
    auth = AntigravityAuthManager(cli)
    models = AntigravityModelManager(cli)
    ctrl = AntigravityAgentController(cli, auth, models)

    store.save_agent_settings(
        AgentSettings(provider="antigravity", auto_project_hud=True, auto_speak_reply=False)
    )
    ao = AgentOrchestrator(store=store, bridge=bridge, antigravity_controller=ctrl)
    ws.agent_orchestrator = ao

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()
    cmd.refresh_antigravity_state(force_cli_probe=True)
    deadline = time.monotonic() + 2.0
    while (not auth.current_status.authenticated or not models.discovered_from_cli) and time.monotonic() < deadline:
        _pump_qt(0.02)

    bar = cmd._search_bar
    assert "Connected" in bar.auth_status_label.text()
    assert bar.account_label.text() == "jarvis.user@gmail.com"
    assert bar.selected_model_id() == "gemini-helium-medium"

    # Change model via combobox and ensure it persists and passes --model on next prompt
    idx_h = bar.model_combo.findData("gemini-4-hydrogen-medium")
    assert idx_h >= 0
    bar.model_combo.setCurrentIndex(idx_h)
    _pump_qt(0.05)
    assert ao.settings.antigravity_model == "gemini-4-hydrogen-medium"

    # Script NDJSON response invoking an Octopus MCP visualization tool + streaming text
    cli.popen_script = [
        json.dumps({"event": "init", "conversation_id": "conv-abc-123"}) + "\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-abc-123",
                    "step_index": 1,
                    "state": "ACTIVE",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {
                        "name": "call_mcp_tool",
                        "parameters": {"ServerName": "octopus", "ToolName": "show_chart"},
                    },
                },
            }
        )
        + "\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-abc-123",
                    "step_index": 1,
                    "state": "DONE",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "duration_seconds": 0.4,
                    "tool_info": {
                        "name": "call_mcp_tool",
                        "parameters": {"ServerName": "octopus", "ToolName": "show_chart"},
                        "output": "Chart displayed.",
                    },
                },
            }
        )
        + "\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-abc-123",
                    "step_index": 2,
                    "state": "ACTIVE",
                    "step_type": "agent_response",
                    "text_delta": "Projected chart via Octopus MCP.",
                },
            }
        )
        + "\n",
        json.dumps(
            {
                "event": "result",
                "result": {
                    "conversation_id": "conv-abc-123",
                    "status": "SUCCESS",
                    "response": "Projected chart via Octopus MCP.",
                },
            }
        )
        + "\n",
    ]

    done: list[dict] = []
    ao.query_finished.connect(lambda _id, res: done.append(res))

    cmd.form7.lineEdit.setText("Plot quarterly GPU usage")
    cmd.ask_agent()
    deadline = time.monotonic() + 3.0
    while not done and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert len(done) == 1
    assert done[0]["mode"] == "antigravity"
    assert done[0]["called_octopus_viz_tool"] is True
    # Because agy invoked show_chart via MCP directly, orchestrator must NOT overwrite with a redundant info HUD
    assert presented == []
    assert "--model" in cli.popen_args_seen[0]
    assert "gemini-4-hydrogen-medium" in cli.popen_args_seen[0]
    assert "--dangerously-skip-permissions" not in cli.popen_args_seen[0]
    assert bar.exec_status_label.text() == "Completed"
    assert "Projected chart" in bar.response_view.toPlainText()
    assert bar.tool_list.count() == 1
    assert "octopus.show_chart" in bar.tool_list.item(0).text()

    # Follow-up prompt preserves conversation continuity via --conversation conv-abc-123
    done.clear()
    cmd.form7.lineEdit.setText("Now summarize it")
    cmd.ask_agent()
    deadline = time.monotonic() + 3.0
    while not done and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert len(cli.popen_args_seen) == 2
    assert "--conversation" in cli.popen_args_seen[1]
    assert "conv-abc-123" in cli.popen_args_seen[1]

    # Expand output toggle preserves text and increases height
    compact_h = bar.response_view.maximumHeight()
    bar.toggle_output_expanded()
    assert bar.response_view.maximumHeight() > compact_h

    # Existing search() multi-search provider still works
    cmd.form7.lineEdit.setText("python asyncio")
    cmd.search()
    assert "python asyncio" in store.get_search_history()

    cmd.close()
    _pump_qt(0.05)


def test_settings_page_antigravity_integration(tmp_path) -> None:
    from octopus.ui.widgets.antigravity_settings import AntigravitySettingsWidget

    cli = _FakeCli(installed=True, signed_in=True, account="settings.user@gmail.com")
    auth = AntigravityAuthManager(cli)
    auth.check_status_sync()
    models = AntigravityModelManager(cli)
    models.discover_sync()

    changed: list[str] = []
    reset_calls: list[bool] = []
    widget = AntigravitySettingsWidget(
        selected_model="gemini-helium-medium",
        conversation_id="conv-xyz-99",
        timeout_sec=240,
        auth_manager=auth,
        model_manager=models,
        on_model_changed=lambda mid: changed.append(mid),
        on_reset_conversation=lambda: reset_calls.append(True),
    )

    assert widget.lbl_auth_status.text() == "Connected"
    assert widget.lbl_account.text() == "settings.user@gmail.com"
    assert widget.selected_model_id() == "gemini-helium-medium"
    assert widget.spin_timeout.value() == 240

    idx_x = widget.combo_model.findData("gemini-helium-xhigh")
    assert idx_x >= 0
    widget.combo_model.setCurrentIndex(idx_x)
    assert changed == ["gemini-helium-xhigh"]

    widget.btn_new_chat.click()
    assert reset_calls == [True]
    widget.close()



def test_cancellation_and_permission_error_visibility(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OCTOPUS_SKIP_AUTO_CLI_PROBE", "1")
    store = StateStore(db_path=tmp_path / "agy_err.db")
    cfg = OctopusConfig()
    ws = WorkspaceManager(config=cfg, store=store)
    le = LayoutEngine(config=cfg)
    vm = VisualizationManager(ws, le, store, "http://127.0.0.1:8766")
    bridge = GuiCommandBridge()
    bridge.register_handler("app.notify", lambda d: {"ok": True})

    cli = _FakeCli(installed=True, signed_in=True, account="user@gmail.com")
    auth = AntigravityAuthManager(cli)
    auth.check_status_sync()
    models = AntigravityModelManager(cli)
    ctrl = AntigravityAgentController(cli, auth, models)

    store.save_agent_settings(
        AgentSettings(provider="antigravity", auto_project_hud=False, auto_speak_reply=False)
    )
    ao = AgentOrchestrator(store=store, bridge=bridge, antigravity_controller=ctrl)
    ws.agent_orchestrator = ao

    cmd = CommanderWindow(ws, vm, bridge)
    ws.commander_window = cmd
    cmd.show()

    # 1. Permission error visibility
    cli.popen_script = [
        json.dumps({"event": "init", "conversation_id": "conv-perm"}) + "\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-perm",
                    "step_index": 1,
                    "state": "ERROR",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {
                        "name": "call_mcp_tool",
                        "parameters": {"ServerName": "octopus-desktop-control", "ToolName": "run_cmd"},
                        "error": {"type": "TOOL_ERROR", "message": "Permission denied for tool run_cmd"},
                    },
                },
            }
        )
        + "\n",
        json.dumps({"event": "result", "result": {"conversation_id": "conv-perm", "status": "SUCCESS", "response": ""}})
        + "\n",
    ]
    failed: list[str] = []
    ao.query_failed.connect(lambda _id, err: failed.append(err))
    cmd.form7.lineEdit.setText("Run desktop command")
    cmd.ask_agent()
    deadline = time.monotonic() + 3.0
    while not failed and time.monotonic() < deadline:
        _pump_qt(0.02)

    assert failed
    assert "permission" in failed[0].lower()
    assert "authorize" in failed[0].lower()
    assert cmd._search_bar.exec_status_label.text() == "Failed"
    assert cmd._search_bar.error_banner.isVisible()

    # 2. Non-blocking slow execution + cancellation
    cli.popen_delay_per_line = 0.25
    cli.popen_script = [
        json.dumps({"event": "init", "conversation_id": "conv-slow"}) + "\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-slow",
                    "step_index": 1,
                    "state": "ACTIVE",
                    "step_type": "agent_response",
                    "text_delta": "Working...",
                },
            }
        )
        + "\n",
        json.dumps({"event": "result", "result": {"conversation_id": "conv-slow", "status": "SUCCESS", "response": "Done"}})
        + "\n",
    ]
    cancelled: list[str] = []
    ao.query_cancelled.connect(lambda rid: cancelled.append(rid))

    cmd.form7.lineEdit.setText("Long running task")
    cmd.ask_agent()
    _pump_qt(0.08)
    assert cmd._search_bar._busy is True
    # Duplicate submit while busy is ignored
    cmd.ask_agent()
    assert len(cli.popen_args_seen) == 2  # still only 1 new run (total 2 with previous test)

    cmd._cancel_active_request()
    deadline = time.monotonic() + 2.0
    while not cancelled and time.monotonic() < deadline:
        _pump_qt(0.02)
    assert len(cancelled) == 1
    assert cmd._search_bar.exec_status_label.text() == "Cancelled"
    assert cmd._search_bar._busy is False

    cmd.close()
    _pump_qt(0.05)


def test_settings_page_antigravity_integration(tmp_path) -> None:
    from octopus.ui.widgets.antigravity_settings import AntigravitySettingsWidget

    cli = _FakeCli(installed=True, signed_in=True, account="settings.user@gmail.com")
    auth = AntigravityAuthManager(cli)
    auth.check_status_sync()
    models = AntigravityModelManager(cli)
    models.discover_sync()

    changed: list[str] = []
    reset_calls: list[bool] = []
    widget = AntigravitySettingsWidget(
        selected_model="gemini-helium-medium",
        conversation_id="conv-xyz-99",
        timeout_sec=240,
        auth_manager=auth,
        model_manager=models,
        on_model_changed=lambda mid: changed.append(mid),
        on_reset_conversation=lambda: reset_calls.append(True),
    )

    assert widget.lbl_auth_status.text() == "Connected"
    assert widget.lbl_account.text() == "settings.user@gmail.com"
    assert widget.selected_model_id() == "gemini-helium-medium"
    assert widget.spin_timeout.value() == 240

    idx_x = widget.combo_model.findData("gemini-helium-xhigh")
    assert idx_x >= 0
    widget.combo_model.setCurrentIndex(idx_x)
    assert changed == ["gemini-helium-xhigh"]

    widget.btn_new_chat.click()
    assert reset_calls == [True]
    widget.close()

