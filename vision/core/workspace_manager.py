"""Central workspace state manager replacing module-level global widget lists."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

from vision.config import VisionConfig
from vision.core.models import (
    AgentSettings,
    ClassicBrowserInfo,
    HudSettings,
    InformationPreferences,
    VisualSettings,
    VoiceSettings,
    WindowMode,
)
from vision.core.storage import StateStore

if TYPE_CHECKING:
    from vision.core.agent_orchestrator import AgentOrchestrator
    from vision.core.async_manager import AsyncManager
    from vision.core.browser_instance_manager import BrowserInstanceManager
    from vision.core.context_manager import ContextManager
    from vision.core.event_bus import EventBus
    from vision.core.intent_router import IntentRouter
    from vision.core.performance_manager import PerformanceManager
    from vision.core.search_service import SearchService
    from vision.providers.antigravity import (
        AntigravityAgentController,
        AntigravityAuthManager,
        AntigravityCliManager,
        AntigravityModelManager,
    )
    from vision.presentation.hud_router import HUDPresentationRouter
    from vision.presentation.information_engine import InformationPresentationEngine
    from vision.ui.browser_window import BrowserWindow
    from vision.ui.chatgpt_window import ChatGptWindow
    from vision.ui.commander_window import CommanderWindow
    from vision.ui.history_window import HistoryWindow
    from vision.ui.intro_window import IntroWindow
    from vision.ui.mdi_host_window import MdiHostWindow
    from vision.ui.nexus_console import NexusConsoleWindow
    from vision.ui.notes_window import NotesWindow
    from vision.ui.system_stats_hud import JarvisSystemStatsHud
    from vision.ui.about_window import AboutWindow
    from vision.voice.voice_controller import VoiceController
    from vision.visual.visual_engine import VisualEngine


class WorkspaceManager:
    """Owns references to active workspace windows, search templates, and launch mode."""

    _active_source_opener: Callable[..., Any] | None = None

    @classmethod
    def dispatch_active_source_url(
        cls,
        url: str,
        *,
        title: str = "",
        source_viz_id: str | None = None,
        originating_hud_id: str | None = None,
        originating_hud_title: str = "",
        research_session_id: str | None = None,
        source_id: str = "",
        new_window: bool = False,
    ) -> dict[str, Any] | None:
        """Route a clicked source URL to the active HUD-scoped VISION Browser handler."""
        if cls._active_source_opener is not None:
            return cls._active_source_opener(
                url,
                title=title,
                source_viz_id=source_viz_id,
                originating_hud_id=originating_hud_id,
                originating_hud_title=originating_hud_title,
                research_session_id=research_session_id,
                source_id=source_id,
                new_window=new_window,
            )
        return None

    def __init__(self, config: VisionConfig, store: StateStore) -> None:
        self.config = config
        self.store = store

        self.ui_mode: str = "nexus"
        self.window_mode: WindowMode = "floating"
        self.gpt_enabled: bool = False
        self.editor_active: bool = True
        self.hud_settings: HudSettings = store.load_hud_settings()
        self.voice_settings: VoiceSettings = store.load_voice_settings()
        self.visual_settings: VisualSettings = store.load_visual_settings()
        self.agent_settings: AgentSettings = store.load_agent_settings()
        self.info_preferences: InformationPreferences = store.load_info_preferences()
        self.voice_controller: VoiceController | None = None
        self.visual_engine: VisualEngine | None = None
        self.agent_orchestrator: AgentOrchestrator | None = None
        self.agent_intelligence: Any = None
        self.preference_engine: Any = None
        self.event_bus: EventBus | None = None
        self.async_manager: AsyncManager | None = None
        self.performance_manager: PerformanceManager | None = None
        self.context_manager: ContextManager | None = None
        self.intent_router: IntentRouter | None = None
        self.search_service: SearchService | None = None
        self.presentation_engine: InformationPresentationEngine | None = None
        self.hud_router: HUDPresentationRouter | None = None
        self.hud_coordinator: Any = None
        self.contextual_knowledge: Any = None
        self.browser_instance_manager: BrowserInstanceManager | None = None
        self.antigravity_cli: AntigravityCliManager | None = None
        self.antigravity_auth: AntigravityAuthManager | None = None
        self.antigravity_models: AntigravityModelManager | None = None
        self.antigravity_controller: AntigravityAgentController | None = None
        self._console_factory: Callable[[], NexusConsoleWindow] | None = None

        self.screen_width: int = 1920
        self.screen_height: int = 1080

        # Active window references (replaces legacy globals)
        self.console_window: NexusConsoleWindow | None = None
        self.intro_window: IntroWindow | None = None
        self.commander_window: CommanderWindow | None = None
        self.system_stats_hud: JarvisSystemStatsHud | None = None
        self.mdi_host: MdiHostWindow | None = None
        self.chatgpt_window: ChatGptWindow | None = None
        self.notes_window: NotesWindow | None = None
        self.history_window: HistoryWindow | None = None
        self.about_window: AboutWindow | None = None

        self.primary_browsers: list[BrowserWindow] = []
        self.extra_browsers: list[BrowserWindow] = []
        self.designer_drafts: list[BrowserWindow] = []

        self.url_templates: list[str] = []
        self.geometries: list[str] = []
        self._source_opener: Callable[..., Any] | None = None

        self.mcp_running: bool = False
        self.mcp_url: str = f"http://{config.mcp_host}:{config.mcp_port}/mcp"
        self.web_assets_url: str = f"http://{config.web_host}:{config.web_port}"

    def set_console_factory(self, factory: Callable[[], NexusConsoleWindow]) -> None:
        """Register a lazy factory for instantiating NexusConsoleWindow on demand."""
        self._console_factory = factory

    def ensure_console_window(self) -> NexusConsoleWindow | None:
        """Return existing NexusConsoleWindow or lazily instantiate it on first open."""
        if self.console_window is None and self._console_factory is not None:
            self.console_window = self._console_factory()
        return self.console_window

    def ensure_mdi_host(self) -> MdiHostWindow:
        """Lazily create and display the QMdiArea host window when needed."""
        if self.mdi_host is None:
            from vision.ui.mdi_host_window import MdiHostWindow

            self.mdi_host = MdiHostWindow(self)
        self.mdi_host.showNormal()
        return self.mdi_host

    def attach_window(self, widget: Any, mode: WindowMode | None = None) -> WindowMode:
        """Attach a window either to the embedded Nexus Canvas, QMdiArea host, or floating."""
        resolved_mode = mode or self.window_mode
        if resolved_mode == "docked":
            if self.console_window is not None:
                self.console_window.attach_to_embedded_canvas(widget)
                return "docked"
            host = self.ensure_mdi_host()
            host.add_subwindow(widget)
            widget.show()
            return "docked"
        widget.show()
        widget.raise_()
        widget.activateWindow()
        self.keep_commander_on_top()
        return "floating"

    def keep_commander_on_top(self) -> None:
        """Keep the bottom searchbar (CommanderWindow) above all HUDs and browsers."""
        cmd = self.commander_window
        if cmd is None:
            return
        try:
            if cmd.isVisible() and hasattr(cmd, "_ensure_topmost"):
                cmd._ensure_topmost()
        except RuntimeError:
            pass

    def set_source_opener(self, opener: Callable[..., Any] | None) -> None:
        """Register the handler that opens clicked source URLs inside VISION Browser HUD."""
        self._source_opener = opener
        if opener is not None:
            WorkspaceManager._active_source_opener = opener

    def open_source_url(
        self,
        url: str,
        *,
        title: str = "",
        source_viz_id: str | None = None,
        originating_hud_id: str | None = None,
        originating_hud_title: str = "",
        research_session_id: str | None = None,
        source_id: str = "",
        new_window: bool = False,
    ) -> dict[str, Any]:
        """Open a source URL inside the originating HUD's dedicated Browser HUD instance."""
        cleaned = (url or "").strip()
        if not cleaned.lower().startswith(("http://", "https://")):
            return {"ok": False, "error": f"Unsupported URL scheme: {cleaned!r}"}
        if self._source_opener is not None:
            return self._source_opener(
                cleaned,
                title=title,
                source_viz_id=source_viz_id,
                originating_hud_id=originating_hud_id,
                originating_hud_title=originating_hud_title,
                research_session_id=research_session_id,
                source_id=source_id,
                new_window=new_window,
            )
        if self.browser_instance_manager is not None:
            hid = (originating_hud_id or source_viz_id or "__standalone__").strip()
            return self.browser_instance_manager.open_source_for_hud(
                {
                    "source_id": source_id,
                    "originating_hud_id": hid,
                    "originating_hud_title": originating_hud_title,
                    "research_session_id": research_session_id or "default",
                    "source_url": cleaned,
                    "source_title": title,
                }
            )
        return {"ok": False, "error": "No Browser HUD handler available"}

    def get_classic_browser_snapshots(self) -> list[ClassicBrowserInfo]:
        """Return status snapshots of all open classic search browser windows."""
        snapshots: list[ClassicBrowserInfo] = []
        for idx, win in enumerate(self.primary_browsers + self.extra_browsers):
            try:
                url = win.current_url()
                frozen = win.is_frozen()
                title = win.windowTitle() or f"Browser {idx + 1}"
            except RuntimeError:
                continue
            snapshots.append(
                ClassicBrowserInfo(index=idx, title=title, url=url, frozen=frozen)
            )
        return snapshots
