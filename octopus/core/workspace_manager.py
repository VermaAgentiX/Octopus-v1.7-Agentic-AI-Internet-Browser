"""Central workspace state manager replacing module-level global widget lists."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from octopus.config import OctopusConfig
from octopus.core.models import ClassicBrowserInfo, HudSettings, WindowMode
from octopus.core.storage import StateStore

if TYPE_CHECKING:
    from octopus.agent.ollama_agent import OllamaOctopusAgent
    from octopus.bridge.qt_bridge import GuiCommandBridge
    from octopus.ui.browser_window import BrowserWindow
    from octopus.ui.chatgpt_window import ChatGptWindow
    from octopus.ui.commander_window import CommanderWindow
    from octopus.ui.history_window import HistoryWindow
    from octopus.ui.intro_window import IntroWindow
    from octopus.ui.mdi_host_window import MdiHostWindow
    from octopus.ui.nexus_console import NexusConsoleWindow
    from octopus.ui.notes_window import NotesWindow
    from octopus.ui.about_window import AboutWindow


class WorkspaceManager:
    """Owns references to active workspace windows, search templates, and launch mode."""

    def __init__(self, config: OctopusConfig, store: StateStore) -> None:
        self.config = config
        self.store = store

        self.ui_mode: str = "nexus"
        self.window_mode: WindowMode = "floating"
        self.gpt_enabled: bool = False
        self.editor_active: bool = True
        self.hud_settings: HudSettings = store.load_hud_settings()

        self.screen_width: int = 1920
        self.screen_height: int = 1080

        # Active window references (replaces legacy globals)
        self.console_window: NexusConsoleWindow | None = None
        self.intro_window: IntroWindow | None = None
        self.commander_window: CommanderWindow | None = None
        self.mdi_host: MdiHostWindow | None = None
        self.chatgpt_window: ChatGptWindow | None = None
        self.notes_window: NotesWindow | None = None
        self.history_window: HistoryWindow | None = None
        self.about_window: AboutWindow | None = None

        self.primary_browsers: list[BrowserWindow] = []
        self.extra_browsers: list[BrowserWindow] = []
        self.designer_drafts: list[BrowserWindow] = []
        self.ollama_agent: OllamaOctopusAgent | None = None

        self.url_templates: list[str] = []
        self.geometries: list[str] = []

        self.mcp_running: bool = False
        self.mcp_url: str = f"http://{config.mcp_host}:{config.mcp_port}/mcp"
        self.web_assets_url: str = f"http://{config.web_host}:{config.web_port}"

    def ensure_mdi_host(self) -> MdiHostWindow:
        """Lazily create and display the QMdiArea host window when needed."""
        if self.mdi_host is None:
            from octopus.ui.mdi_host_window import MdiHostWindow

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
        return "floating"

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

    def get_ollama_agent(self, bridge: GuiCommandBridge) -> OllamaOctopusAgent:
        """Lazily create and return the shared local Ollama agent bound to GuiCommandBridge."""
        if self.ollama_agent is None:
            from octopus.agent.ollama_agent import OllamaOctopusAgent

            self.ollama_agent = OllamaOctopusAgent(
                model=self.config.ollama_model,
                ollama_url=self.config.ollama_url,
                bridge=bridge,
            )
        return self.ollama_agent

    def ask_ai(self, query: str, bridge: GuiCommandBridge) -> None:
        """Dispatch a natural-language query to the local Ollama model in the background."""
        cleaned = query.strip()
        if not cleaned:
            return
        self.store.add_search_query(cleaned, mode="ollama_ai")
        agent = self.get_ollama_agent(bridge)
        agent.ask_in_background(cleaned, bridge)
