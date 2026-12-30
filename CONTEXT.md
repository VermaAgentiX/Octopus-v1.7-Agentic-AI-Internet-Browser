# OCTOPUS v1.71 — Agent & Developer Context (`CONTEXT.md`)

> **Read this file first.** It gives any AI coding agent or developer complete architectural, module, MCP, Ollama AI, UI, spatial HUD, and testing context for this workspace (`mcp_integration` branch) without needing to scan the entire repository.

---

## 1. Project Overview & Tech Stack

**Octopus** (*Organised, Comprehensive, Tool, Offering, Parallel & Universal Searches*) is a **J.A.R.V.I.S.-style Agentic Spatial Visual Intelligence & Multi-Search Desktop Platform** for Windows.

- **GUI & Web Rendering**: `PySide6` (`>=6.7.1`) + `Qt WebEngine` + `QWebChannel` (+ `QtMultimedia` for `tts_engine.py`)
- **Agent Protocols**:
  - `fastmcp` (`>=2.0.0`, Streamable HTTP + optional stdio proxy) + `uvicorn` + `httpx`
  - Local `ollama` (`>=0.4.0`) tool-calling agent (`qwen2.5:7b` default) via `octopus/agent/ollama_agent.py` and `ollama_octopus_agent.py`
- **Validation & Persistence**: `pydantic` (`>=2.7.0`) v2 + `sqlite3` (`octopus_state.db`) + legacy CSV/JSON adapters (`layouts.json`, `data_url.json`, `searches_list.csv`)
- **Visual Libraries (Bundled Offline in `octopus/assets/web/vendor/`)**: `plotly.min.js`, `mermaid.min.js`, `cytoscape.min.js`, `highlight.min.js`, `marked.min.js`, `purify.min.js`, `qwebchannel.js`
- **Speech / Utilities**: `SpeechRecognition`, `pyttsx3`, `edge-tts` (used in `tts_engine.py`), `pandas`, `googlesearch-python`, `reportlab`, `Pillow`, `PyAutoGUI`, `pyperclip`, `pywin32`
- **Tests**: `pytest` (`>=8.0.0`) — **16 tests** passing in `tests/`

---

## 2. Entry Points & Startup Flow

| Entry / Flag | Behavior | File |
|---|---|---|
| `python main.py` (default) | Launches `run_app(ui_mode="nexus")` with `NexusConsoleWindow`, `LocalWebAssetServer` (`:8766`), and `McpServerRunner` (`:8765/mcp`). | `main.py`, `octopus/app.py` |
| `python main_test.py` | Same `run_app(ui_mode="nexus")` bootstrap (kept for dual-entrypoint compatibility). | `main_test.py`, `octopus/app.py` |
| `--hud` | Launches directly into floating `CommanderWindow` without opening `NexusConsoleWindow`. | `octopus/app.py` |
| `--legacy` | Launches legacy `IntroWindow`. | `octopus/app.py` |
| `python octopus_mcp_stdio.py` | Stdio-to-HTTP FastMCP proxy forwarding to `OCTOPUS_MCP_URL` (default `http://127.0.0.1:8765/mcp`). | `octopus_mcp_stdio.py` |
| `python ollama_octopus_agent.py` | Interactive CLI bridge connecting local Ollama (`qwen2.5:7b`) to a running Octopus FastMCP server. | `ollama_octopus_agent.py` |

### Default Network Ports & Env Overrides (`octopus/config.py`)
- **FastMCP Streamable HTTP**: `127.0.0.1:8765/mcp` (`OCTOPUS_MCP_HOST`, `OCTOPUS_MCP_PORT`, `OCTOPUS_MCP_TOKEN`, `OCTOPUS_CMD_TIMEOUT=15.0`)
- **Local Static Web Assets**: `127.0.0.1:8766` (`OCTOPUS_WEB_PORT`, falls back to ephemeral port if occupied)
- **Local Ollama Backend**: `http://127.0.0.1:11434` (`OCTOPUS_OLLAMA_URL`), model `qwen2.5:7b` (`OCTOPUS_OLLAMA_MODEL`)

---

## 3. Core Architecture & Threading Model

```text
External MCP Client (HTTP :8765/mcp or Stdio Proxy)   OR   Local Ollama Agent (Daemon Thread)
   │                                                          │
   ▼                                                          ▼
McpServerRunner (uvicorn + FastMCP)                    OllamaOctopusAgent (qwen2.5:7b)
   │  bridge.dispatch_async(...)                              │  bridge.dispatch_sync(...)
   └──────────────────────────┬───────────────────────────────┘
                              ▼
             GuiCommandBridge (Qt QueuedConnection + Future)
                 executes strictly on Qt main GUI thread
                              │
                              ▼
                     VisualizationManager
        ├──► LayoutEngine (9 spatial zones + grid/focus/columns/rows/cascade)
        ├──► StateStore (SQLite octopus_state.db + CSV/JSON)
        └──► VisualizationWindow (Chromeless translucent QMainWindow + QWebEngineView)
                └──► QWebChannel <-> LocalWebAssetServer (:8766) <-> viz_shell.html + 13 JS renderers
```

### Critical Thread & Qt Rules
1. **Strict GUI Thread Isolation**: All Qt widget operations MUST run on the Qt main thread via `GuiCommandBridge` (`dispatch_sync` / `dispatch_async`). Never mutate widgets from `uvicorn` or Ollama worker threads.
2. **Shared WebEngine Profile**: All `VisualizationWindow` instances share one off-the-record `QWebEngineProfile` (`_get_shared_viz_profile()`) with `LocalContentCanAccessRemoteUrls=False` and `JavascriptCanAccessClipboard=False`.
3. **Offscreen Testing**: `tests/conftest.py` / tests use `QT_QPA_PLATFORM=offscreen`; `VisualizationWindow` and `HolographicToast` skip animations when running offscreen.

---

## 4. Complete Module Map

### `octopus/core/` — Engine, Schemas, Persistence, Spatial Layout
- `models.py`: Pydantic v2 contracts for all 13 `VizType`s (`information`, `circular_scanner`, `dashboard`, `chart`, `comparison`, `diagram`, `knowledge_graph`, `timeline`, `research`, `code`, `image_gallery`, `webpage`, `custom_hud`), `WindowGeometry` (pixels, `x_pct`/`y_pct`/`w_pct`/`h_pct`, and `SpatialZone`), `PresentVisualizationRequest`, `PresentationPanelSpec`, `StatusIndicatorItem`, `ProgressIndicatorItem`, `CircularScannerPayload`, `HudSettings` (`glass_opacity=0.38`, `always_on_top_default=True`), `NotificationPayload`, `CustomHudPayload` (blocks `qwebchannel`, `octopusbridge`, `window.parent`, `window.top`, `top.location`, `parent.location`, `file://`), and `validate_viz_payload()`. Includes tolerant aliases for LLM outputs (`InformationPayload.content`, `GraphNode.name`, `TimelineEvent.year`).
- `viz_manager.py`: Persistent HUD lifecycle (`create_or_replace`, `update_visualization` with `merge`/`append`/`replace`, `present_visualization` multi-panel spatial orchestrator, `set_window_state` for `visible`/`minimized`/`collapsed`/`pinned`/`click_through`, `close_visualization`, `arrange_workspace`, `apply_hud_settings`).
- `layout_engine.py`: Resolves pixel, percentage, tiled presets (`grid`, `focus_left`, `focus_right`, `columns`, `rows`, `cascade`), and 9-zone spatial coordinates (`center`, `top_center`, `top_left`, `top_right`, `left`, `right`, `bottom_left`, `bottom`, `bottom_right`) within `availableGeometry()` minus `commander_reserved_height=90`, avoiding overlaps across up to 9 simultaneous HUDs.
- `workspace_manager.py`: Central runtime registry holding references to `console_window`, `intro_window`, `commander_window`, `mdi_host`, `chatgpt_window`, `notes_window`, `history_window`, `about_window`, `primary_browsers`, `extra_browsers`, `designer_drafts`, `ollama_agent`, and `hud_settings`. Provides `get_ollama_agent()` and `ask_ai()`.
- `storage.py`: `StateStore` managing SQLite (`octopus_state.db`: `visualizations`, `search_history`, `bookmarks`, `app_settings` using `hud_settings_v2`) plus legacy `layouts.json`, `data_url.json`, and `searches_list.csv`.

### `octopus/agent/` & Root AI/Voice Scripts
- `octopus/agent/ollama_agent.py`: `OllamaOctopusAgent` with `build_compact_ollama_tools()` (tuned for local 7B models), `normalize_tool_arguments()` (coerces dict facts, diagram aliases, stringified JSON, invalid URLs), automatic GPU VRAM context fallback (`4096 → 3072 → 2048`), `_dispatch_to_bridge()`, `ask()`, `ask_in_background()`, and `list_local_ollama_models()`.
- `ollama_octopus_agent.py`: Standalone CLI loop connecting `OllamaOctopusAgent` to the HTTP FastMCP server (`fastmcp.Client`).
- `tts_engine.py` & `test.py`: Standalone PySide6 `VoiceEngine` (`TTSWorker` running `edge_tts` + `QMediaPlayer` with `en-US-GuyNeural`).

### `octopus/bridge/` & `octopus/mcp_server/` — Cross-Thread & FastMCP
- `bridge/qt_bridge.py`: `GuiCommandBridge` (`dispatch_sync`, `dispatch_async`, MCP telemetry signals, and Ollama `ai_status_changed`, `ai_tool_event`, `ai_response_ready`, `ai_error_ready`, `ai_models_loaded`).
- `mcp_server/server.py`: `McpServerRunner` hosting `FastMCP` via `uvicorn` on a daemon thread.
- `mcp_server/tools.py` (mirrored in `octopus_mcp_stdio.py`): Registers **26 MCP tools**, **1 resource** (`octopus://presentation-capabilities`), and **1 prompt** (`autonomous_presentation_guide`):
  - **Orchestrator (1)**: `present_visualization`
  - **Projections (13)**: `show_information`, `show_circular_scanner`, `show_dashboard`, `show_chart`, `show_comparison`, `show_diagram`, `show_knowledge_graph`, `show_timeline`, `show_research`, `show_code`, `show_image_gallery`, `show_webpage`, `show_custom_hud`
  - **Lifecycle & Layout (6)**: `update_visualization`, `close_visualization`, `close_all_visualizations`, `list_visualizations`, `get_visualization_status`, `arrange_workspace`
  - **Telemetry & Alerts (6)**: `get_application_status`, `get_octopus_status`, `get_active_windows`, `get_agent_connection_status`, `get_system_information`, `notify_user`

### `octopus/viz/` & `octopus/assets/web/` — Holographic HUD Layer
- `viz/viz_window.py`: `VisualizationWindow` (`HoloProjectionWindow` alias) — chromeless translucent `QMainWindow` (`Qt.FramelessWindowHint`, `WA_TranslucentBackground`, optional `WindowTransparentForInput` click-through), `_HoloGlassCanvas` (`rgba(3, 20, 30, 0.38)` glass + cyan/turquoise/amber corner ticks; zero rectangular frame for `circular_scanner`), hover-only micro-control pill (`_hover_bar`: drag grip, collapse, pin, expand, close), 8px edge resizing, and `QPropertyAnimation` fade-in/out.
- `viz/web_server.py`: `LocalWebAssetServer` serving `octopus/assets/web` on `:8766` with `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- `viz/channel_adapter.py`: `VizChannelAdapter` for JS ↔ Qt `QWebChannel` ready/UI events.
- `assets/web/viz_shell.html`, `styles/hud.css`, `renderers/core.js`, and **13 renderers**:
  - `information.js`, `circular_scanner.js`, `comparison.js`, `chart.js`, `diagram.js`, `knowledge_graph.js`, `timeline.js`, `dashboard.js`, `research.js`, `code.js`, `image_gallery.js`, `custom_hud.js` (sandboxed `<iframe sandbox="allow-scripts">`), plus `webpage` via `BrowserWindow`.
  - `core.js` provides `deepMerge`, `appendPayload`, `renderMarkdown` (`marked` + `DOMPurify`), `renderIndicators` (status/progress components), ambient particle canvas, and `applySettings`.

### `octopus/ui/` — Desktop Windows & Theme
- `nexus_console.py`: `NexusConsoleWindow` with 7 workspace tabs:
  - `01 Command Deck` (hero + `ASK QWEN 2.5 AI` / `LAUNCH MULTI-SEARCH` / `LAUNCH DEMO VIZ` / `FLOAT COMMANDER HUD` + KPIs + 2×2 control nodes)
  - `02 Visual HUDs` (active registry table with `Focus`, `Collapse`, `Pin Top`, `Click-Through`, `Close`, `Tile Floating`, and embedded `QMdiArea` stage)
  - `03 Multi-Search Grid` (custom CSV layout designer)
  - `04 Research / History` (search history + bookmarks)
  - `05 MCP Uplink` (config copy + 26-tool reference table)
  - `06 System & HUD` (persisted glass opacity/animation/scanlines/particles/always-on-top/low-GPU settings + live Windows RAM/MCP monitor)
  - `07 Local AI (Qwen2.5)` (model selector, quick prompts, live AI transcript & tool-call stream)
- `commander_window.py`: Floating bottom-center dock with `ASK AI`, `AI ON/OFF` mode toggle (pressing `Enter` asks Qwen2.5 7B when ON, or broadcasts multi-search when OFF), `MIC`, `EXPLORE`, `TILE`, `CONSOLE`, `HIDE`, and full menus.
- `hud_toast.py`: `HolographicToast` floating translucent notification banner.
- `browser_window.py`, `chatgpt_window.py`, `notes_window.py`, `history_window.py`, `about_window.py`, `mdi_host_window.py`, `intro_window.py`: Unified J.A.R.V.I.S. holographic styling.
- `theme.py`: `THEMES` (`jarvis_hud` default, `obsidian_neural`, `cyber_cyan`, `crimson_kernel`, `amber_breaker`) + `build_nexus_stylesheet()`.

*(Legacy root files `intro.py`, `designer.py`, `head.py`, `notes.py`, `about.py`, `form_history.py`, `window4.py`, `researcher.py`, `oop.py`, `snap.py`, `tester.py`, `test_code.py`, and `UML/*.ui` are retained for legacy/Qt Designer compatibility.)*

---

## 5. Development & Testing Commands (Windows PowerShell)

```powershell
# Run the main desktop application (Console + FastMCP :8765 + Web Assets :8766)
.\.venv\Scripts\python.exe main.py

# Run floating Commander HUD only
.\.venv\Scripts\python.exe main.py --hud

# Run CLI Ollama <-> Octopus MCP bridge (requires main.py running)
.\.venv\Scripts\python.exe ollama_octopus_agent.py

# Run full pytest suite (16 tests)
.\.venv\Scripts\python.exe -m pytest -v tests/
```

### Test Suite Coverage (`tests/`)
- `tests/test_mcp_roundtrip.py` — Thread-safe FastMCP HTTP round-trip
- `tests/test_ui_and_all_tools.py` — Local web asset server, all UI windows instantiation, all visualization & telemetry MCP tools + `present_visualization` + resource/prompt
- `tests/test_viz_engine.py` — URL/payload/custom-HUD sandbox validation, deep merge/append, SQLite persistence, `LayoutEngine` bounds & 9-HUD non-overlapping spatial constellation, `VisualizationManager` lifecycle
- `tests/test_ollama_agent.py` — Compact Ollama tool schema sizing, LLM argument normalization, VRAM `num_ctx` fallback (`4096 → 3072`), bridge dispatch, and UI AI controls wiring
