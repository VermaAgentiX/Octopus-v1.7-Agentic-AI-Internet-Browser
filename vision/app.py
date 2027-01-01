"""Application bootstrap wiring Qt GUI, VisualizationManager, WebAssetServer, and FastMCP."""

from __future__ import annotations

import argparse
import ctypes
import importlib
import os
import platform
import sys
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication

from vision.bridge.handlers import register_bridge_handlers
from vision.bridge.qt_bridge import GuiCommandBridge
from vision.config import VisionConfig
from vision.core.async_manager import AsyncManager
from vision.core.event_bus import EventBus
from vision.core.layout_engine import LayoutEngine
from vision.core.performance_manager import PerformanceManager
from vision.core.storage import StateStore
from vision.core.viz_manager import VisualizationManager
from vision.core.workspace_manager import WorkspaceManager

if TYPE_CHECKING:
    from vision.voice.voice_controller import VoiceController

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "AgentOrchestrator": ("vision.core.agent_orchestrator", "AgentOrchestrator"),
    "McpServerRunner": ("vision.mcp_server.server", "McpServerRunner"),
    "CommanderWindow": ("vision.ui.commander_window", "CommanderWindow"),
    "HolographicToast": ("vision.ui.hud_toast", "HolographicToast"),
    "IntroWindow": ("vision.ui.intro_window", "IntroWindow"),
    "JarvisStartupHud": ("vision.ui.jarvis_startup_hud", "JarvisStartupHud"),
    "JarvisVoiceHud": ("vision.ui.jarvis_startup_hud", "JarvisVoiceHud"),
    "NexusConsoleWindow": ("vision.ui.nexus_console", "NexusConsoleWindow"),
    "JarvisSystemStatsHud": ("vision.ui.system_stats_hud", "JarvisSystemStatsHud"),
    "LocalWebAssetServer": ("vision.viz.web_server", "LocalWebAssetServer"),
    "VisualEngine": ("vision.visual.visual_engine", "VisualEngine"),
    "SpeechPriority": ("vision.voice.speech_queue", "SpeechPriority"),
    "VoiceController": ("vision.voice.voice_controller", "VoiceController"),
}


def __getattr__(name: str) -> Any:
    spec = _LAZY_EXPORTS.get(name)
    if spec is not None:
        mod = importlib.import_module(spec[0])
        return getattr(mod, spec[1])
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def get_system_telemetry(workspace: WorkspaceManager, viz_manager: VisualizationManager) -> dict:
    """Gather lightweight host hardware & VISION runtime telemetry without extra dependencies."""
    mem_total_mb = 0
    mem_avail_mb = 0
    mem_pct = 0
    if sys.platform == "win32":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                mem_total_mb = int(stat.ullTotalPhys // (1024 * 1024))
                mem_avail_mb = int(stat.ullAvailPhys // (1024 * 1024))
                mem_pct = int(stat.dwMemoryLoad)
        except Exception:
            pass

    bounds = viz_manager.layout_engine.get_workspace_bounds()
    return {
        "ok": True,
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpu_cores": os.cpu_count() or 1,
        "python_version": platform.python_version(),
        "memory_total_mb": mem_total_mb,
        "memory_available_mb": mem_avail_mb,
        "memory_load_percent": mem_pct,
        "screen_width": workspace.screen_width,
        "screen_height": workspace.screen_height,
        "available_bounds": {
            "x": bounds.x(),
            "y": bounds.y(),
            "width": bounds.width(),
            "height": bounds.height(),
        },
        "active_visualizations": len(viz_manager.list_records()),
        "active_browsers": len(workspace.primary_browsers) + len(workspace.extra_browsers),
        "hud_settings": workspace.hud_settings.model_dump(),
    }


def _register_bridge_handlers(
    bridge: GuiCommandBridge,
    viz_manager: VisualizationManager,
    voice_controller: VoiceController | None = None,
) -> None:
    """Backward-compatible wrapper delegating to `vision.bridge.handlers.register_bridge_handlers`."""
    register_bridge_handlers(bridge, viz_manager, voice_controller=voice_controller)


def run_app(ui_mode: str = "nexus", argv: list[str] | None = None) -> int:
    """Launch the VISION Agentic Visual Intelligence Platform with non-blocking lazy bootstrap."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--hud", action="store_true", help="Launch directly into Floating Commander HUD")
    parser.add_argument("--console", action="store_true", help="Launch directly into Control Console Dashboard")
    parser.add_argument("--legacy", action="store_true", help="Launch legacy IntroWindow UI")
    args, qt_args = parser.parse_known_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication([sys.argv[0], *qt_args])

    perf = PerformanceManager()
    perf.mark_startup_milestone("qt_ready_ms")
    event_bus = EventBus()
    async_manager = AsyncManager.global_instance()

    config = VisionConfig()
    store = StateStore()

    workspace = WorkspaceManager(config=config, store=store)
    workspace.ui_mode = ui_mode
    workspace.event_bus = event_bus
    workspace.async_manager = async_manager
    workspace.performance_manager = perf

    screen = app.primaryScreen()
    if screen is not None:
        geom = screen.geometry()
        workspace.screen_width = geom.width()
        workspace.screen_height = geom.height()

    layout_engine = LayoutEngine(config=config)
    viz_manager = VisualizationManager(
        workspace=workspace,
        layout_engine=layout_engine,
        store=store,
        web_base_url=workspace.web_assets_url,
    )
    bridge = GuiCommandBridge()

    def _create_console():
        from vision.ui.nexus_console import NexusConsoleWindow

        c = NexusConsoleWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
        )
        workspace.console_window = c
        return c

    workspace.set_console_factory(_create_console)

    runtime: dict[str, Any] = {
        "initialized": False,
        "web_server": None,
        "mcp_runner": None,
        "voice_controller": None,
        "visual_engine": None,
        "agent_orchestrator": None,
        "hud_coordinator": None,
        "voice_hud": None,
        "system_stats_hud": None,
    }

    def _init_subsystems(*, start_mcp_wait: bool = False) -> None:
        if runtime["initialized"]:
            return
        runtime["initialized"] = True

        from vision.animations.animation_manager import AnimationManager
        from vision.core.agent_intelligence import AgentIntelligenceEngine
        from vision.core.agent_orchestrator import AgentOrchestrator
        from vision.hud.hud_coordinator import HudCoordinator
        from vision.mcp_server.server import McpServerRunner
        from vision.mcp_server.session_registry import AgentSessionRegistry
        from vision.ui.jarvis_startup_hud import JarvisVoiceHud
        from vision.ui.system_stats_hud import JarvisSystemStatsHud
        from vision.visual.visual_engine import VisualEngine
        from vision.viz.web_server import LocalWebAssetServer
        from vision.voice.voice_controller import VoiceController

        async_manager.submit(store.ensure_legacy_files, task_id="init-legacy-files")

        web_server = LocalWebAssetServer(host=config.web_host, port=config.web_port)
        web_base_url = web_server.start()
        workspace.web_assets_url = web_base_url
        viz_manager.web_base_url = web_base_url.rstrip("/")

        voice_controller = VoiceController(store=store)
        workspace.voice_controller = voice_controller
        voice_controller.voice_log.connect(bridge.log_event)
        voice_controller.bind_event_bus(event_bus)

        visual_engine = VisualEngine(store=store, voice_controller=voice_controller)
        workspace.visual_engine = visual_engine
        visual_engine.visual_log.connect(bridge.log_event)

        agent_orchestrator = AgentOrchestrator(
            store=store,
            bridge=bridge,
            voice_controller=voice_controller,
            visual_engine=visual_engine,
            event_bus=event_bus,
            performance_manager=perf,
            async_manager=async_manager,
            viz_manager=viz_manager,
        )
        agent_intelligence = AgentIntelligenceEngine(
            event_bus=event_bus,
            performance_manager=perf,
        )
        workspace.agent_orchestrator = agent_orchestrator
        workspace.antigravity_cli = agent_orchestrator.antigravity_cli
        workspace.antigravity_auth = agent_orchestrator.antigravity_auth
        workspace.antigravity_models = agent_orchestrator.antigravity_models
        workspace.antigravity_controller = agent_orchestrator.antigravity_controller
        agent_orchestrator.antigravity_auth.refresh_status_async()
        agent_orchestrator.antigravity_models.discover_async()
        workspace.agent_intelligence = agent_intelligence
        workspace.context_manager = agent_orchestrator.context_mgr
        workspace.intent_router = agent_orchestrator.intent_router
        workspace.search_service = agent_orchestrator.search_service
        workspace.presentation_engine = agent_orchestrator.presentation_engine
        workspace.hud_router = agent_orchestrator.hud_router
        workspace.preference_engine = agent_orchestrator.hud_router.preference_engine
        agent_orchestrator.knowledge_engine.agent_intelligence = agent_intelligence
        workspace.contextual_knowledge = agent_orchestrator.knowledge_engine
        agent_orchestrator.agent_log.connect(bridge.log_event)
        agent_orchestrator.settings_changed.connect(
            lambda ag_s: voice_controller.engine.set_agent_credentials(ag_s.provider, ag_s.api_key)
        )

        anim_mgr = AnimationManager(
            low_gpu_mode=workspace.hud_settings.low_gpu_mode,
            animations_enabled=workspace.hud_settings.animations_enabled and workspace.info_preferences.animations_enabled,
        )
        hud_coordinator = HudCoordinator(
            event_bus=event_bus,
            layout_engine=layout_engine,
            agent_orchestrator=agent_orchestrator,
            agent_intelligence=agent_intelligence,
            info_preferences=workspace.info_preferences,
            preference_engine=workspace.preference_engine,
            voice_controller=voice_controller,
            visual_engine=visual_engine,
            animation_manager=anim_mgr,
            source_opener=viz_manager.open_source_in_browser,
        )
        workspace.hud_coordinator = hud_coordinator

        _register_bridge_handlers(bridge, viz_manager, voice_controller=voice_controller)

        session_registry = AgentSessionRegistry(event_bus=event_bus)
        workspace.session_registry = session_registry
        mcp_runner = McpServerRunner(
            config=config,
            bridge=bridge,
            event_bus=event_bus,
            session_registry=session_registry,
        )
        mcp_runner.start(wait=start_mcp_wait)
        workspace.mcp_running = mcp_runner.last_error is None

        voice_hud = JarvisVoiceHud(on_stop_requested=voice_controller.stop_speaking)
        voice_controller.speaking_state_changed.connect(voice_hud.on_speaking_state_changed)

        system_stats_hud = JarvisSystemStatsHud()
        system_stats_hud.set_low_gpu_mode(workspace.hud_settings.low_gpu_mode)
        workspace.system_stats_hud = system_stats_hud

        def _open_profiler_from_stats() -> None:
            from vision.monitoring.performance_profiler import PerformanceProfilerHud

            prof = runtime.get("perf_hud")
            if prof is None:
                prof = PerformanceProfilerHud(perf)
                runtime["perf_hud"] = prof
            prof.show()
            prof.raise_()

        system_stats_hud.profiler_requested.connect(_open_profiler_from_stats)

        runtime.update(
            {
                "web_server": web_server,
                "mcp_runner": mcp_runner,
                "voice_controller": voice_controller,
                "visual_engine": visual_engine,
                "agent_orchestrator": agent_orchestrator,
                "hud_coordinator": hud_coordinator,
                "voice_hud": voice_hud,
                "system_stats_hud": system_stats_hud,
            }
        )
        perf.mark_startup_milestone("subsystems_ready_ms")

    def _shutdown() -> None:
        if runtime["agent_orchestrator"] is not None and runtime["agent_orchestrator"].antigravity_controller is not None:
            runtime["agent_orchestrator"].antigravity_controller.cancel()
        if runtime["hud_coordinator"] is not None:
            runtime["hud_coordinator"].shutdown()
        if runtime["system_stats_hud"] is not None:
            runtime["system_stats_hud"].close()
        if runtime["voice_hud"] is not None:
            runtime["voice_hud"].close()
        if runtime["visual_engine"] is not None:
            runtime["visual_engine"].shutdown()
        if runtime["voice_controller"] is not None:
            runtime["voice_controller"].shutdown()
        if runtime["mcp_runner"] is not None:
            runtime["mcp_runner"].stop()
        if runtime["web_server"] is not None:
            runtime["web_server"].stop()
        async_manager.shutdown()
        store.close()

    app.aboutToQuit.connect(_shutdown)

    if args.hud:
        _init_subsystems()
        from vision.ui.commander_window import CommanderWindow

        workspace.editor_active = False
        commander = CommanderWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            restore_last_urls=False,
        )
        workspace.commander_window = commander
        commander.show()
        perf.mark_startup_milestone("first_window_ms")
    elif args.legacy or ui_mode in {"classic", "responsive"}:
        _init_subsystems()
        from vision.ui.intro_window import IntroWindow

        intro = IntroWindow(
            workspace=workspace,
            viz_manager=viz_manager,
            bridge=bridge,
            ui_mode="responsive" if ui_mode == "responsive" else "classic",
        )
        workspace.intro_window = intro
        intro.show()
        perf.mark_startup_milestone("first_window_ms")
    elif args.console:
        _init_subsystems()
        console = _create_console()
        console.show()
        perf.mark_startup_milestone("first_window_ms")
    else:
        workspace.editor_active = False

        def _ensure_commander():
            _init_subsystems()
            if workspace.commander_window is None:
                from vision.ui.commander_window import CommanderWindow

                workspace.commander_window = CommanderWindow(
                    workspace=workspace,
                    viz_manager=viz_manager,
                    bridge=bridge,
                    restore_last_urls=False,
                )
            return workspace.commander_window

        def _reveal_commander() -> None:
            cmd = _ensure_commander()
            vh = runtime["voice_hud"]
            sh = runtime["system_stats_hud"]
            if vh is not None:
                vh.set_suppressed(False)
            if sh is not None and workspace.agent_settings.show_system_hud:
                sh.show()
            cmd.show()
            cmd.raise_()
            cmd.activateWindow()
            cmd.form7.lineEdit.setFocus()

        if workspace.agent_settings.show_startup_hud:
            from vision.ui.jarvis_startup_hud import JarvisStartupHud

            startup_hud = JarvisStartupHud()
            startup_hud.finished.connect(_reveal_commander)
            startup_hud.show()
            perf.mark_startup_milestone("first_window_ms")

            def _deferred_boot() -> None:
                _init_subsystems()
                vc = runtime["voice_controller"]
                vh = runtime["voice_hud"]
                if vh is not None:
                    vh.set_suppressed(True)
                if vc is not None:
                    vc.speaking_state_changed.connect(startup_hud.set_speaking)
                    if (
                        vc.settings.enabled
                        and not vc.settings.muted
                        and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
                    ):
                        from vision.voice.speech_queue import SpeechPriority

                        vc.speak_text(
                            "J.A.R.V.I.S. online. Holographic interface ready.",
                            priority=SpeechPriority.HIGH,
                        )
                _ensure_commander()

            QTimer.singleShot(0, _deferred_boot)
        else:
            _reveal_commander()
            perf.mark_startup_milestone("first_window_ms")

    return app.exec()
