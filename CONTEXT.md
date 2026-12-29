# OCTOPUS v1.71 — Agent & Developer Context (`CONTEXT.md`)

> **Read this file first.** It gives any AI coding agent or developer complete architectural, module, MCP, UI, visual, voice, and testing context without needing to scan the repository.

---

## 1. Project Overview & Tech Stack

**Octopus** is a **J.A.R.V.I.S.-style Agentic Spatial Visual Intelligence & Multi-Search Desktop Platform** for Windows.

- **GUI & Web Rendering**: `PySide6` (`>=6.7.1`) + `Qt WebEngine` + `QWebChannel` + `QtMultimedia`
- **Agent Protocol**: `fastmcp` (`>=2.0.0`, Streamable HTTP + optional stdio proxy) + `uvicorn` + `httpx`
- **Validation & Persistence**: `pydantic` (`>=2.7.0`) v2 + `sqlite3` (`octopus_state.db`) + legacy CSV/JSON adapters
- **Voice Intelligence**: `edge-tts` (`>=7.0.0`, bilingual English + Hindi neural voices), `SpeechRecognition`
- **Visual Libraries (Bundled Offline)**: `plotly.min.js`, `mermaid.min.js`, `cytoscape.min.js`, `highlight.min.js`, `marked.min.js`, `purify.min.js`, `qwebchannel.js`
- **Tests**: `pytest` (`>=8.0.0`) — **35 tests** in `tests/`

---

## 2. Entry Points & Startup Flow

| Entry / Flag | Behavior | File |
|---|---|---|
| `python main.py` (default) | Shows `JarvisStartupHud` (`420×420` animated circular splash + startup Edge TTS greeting), then closes splash and reveals bottom floating `CommanderWindow` + top-left `JarvisSystemStatsHud` (`228×228`). `NexusConsoleWindow` is instantiated **hidden** and opens on demand via the Console icon. | `main.py`, `octopus/app.py` |
| `--hud` | Launches directly into floating `CommanderWindow` without splash. | `octopus/app.py` |
| `--console` | Launches directly into visible `NexusConsoleWindow`. | `octopus/app.py` |
| `--legacy` | Launches legacy `IntroWindow`. | `octopus/app.py` |
| `python octopus_mcp_stdio.py` | Optional stdio-to-HTTP FastMCP proxy forwarding to `OCTOPUS_MCP_URL` (default `http://127.0.0.1:8765/mcp`). | `octopus_mcp_stdio.py` |

### Default Network Ports & Env Overrides (`octopus/config.py`)
- **FastMCP HTTP Server**: `127.0.0.1:8765/mcp` (`OCTOPUS_MCP_HOST`, `OCTOPUS_MCP_PORT`, `OCTOPUS_MCP_TOKEN`, `OCTOPUS_CMD_TIMEOUT=15.0`)
- **Local Static Web Assets**: `127.0.0.1:8766` (`OCTOPUS_WEB_PORT`, falls back to ephemeral port if occupied)

---

## 3. Core Architecture & Threading Model

```text
External MCP Client (HTTP :8765/mcp or Stdio Proxy)
   │
   ▼
McpServerRunner (daemon thread + uvicorn + FastMCP)
   │  bridge.dispatch_async(action, payload)
   ▼
GuiCommandBridge (Qt QueuedConnection + concurrent.futures.Future)
   │  executes strictly on Qt main GUI thread
   ▼
VisualizationManager / AgentOrchestrator / VoiceController / VisualEngine
   ├──► LayoutEngine (9 spatial zones + grid/columns/rows/cascade)
   ├──► StateStore (SQLite octopus_state.db)
   └──► VisualizationWindow (Frameless translucent QMainWindow + QWebEngineView)
           └──► QWebChannel <-> LocalWebAssetServer (:8766) <-> viz_shell.html + JS renderers
```

### Critical Thread & Qt Rules
1. **Strict GUI Thread Isolation**: All Qt widget operations MUST run on the Qt main thread via `GuiCommandBridge`. Never mutate widgets from `uvicorn` or worker threads.
2. **Shared WebEngine Profile**: All `VisualizationWindow` instances share one off-the-record `QWebEngineProfile` (`_get_shared_viz_profile()`) with `LocalContentCanAccessRemoteUrls=False` and `JavascriptCanAccessClipboard=False`.
3. **Never Animate `b"geometry"` on `QWebEngineView` During Show/Hide**: Resizing a translucent Chromium viewport on every frame causes severe stutter. Use `windowOpacity` (`QPropertyAnimation`) on Qt + GPU-composited CSS `transform`/`opacity` (`holoMaterialize`) inside `hud.css`. Keep `_geo_anim` strictly for hover `+15%` expansion (`InOutCubic`, `200ms`).
4. **Offscreen Tests**: Under `QT_QPA_PLATFORM=offscreen` (configured in `tests/conftest.py`), skip wall-clock fade/scan timers so tests complete deterministically and quickly.

---

## 4. Complete Module Map

### `octopus/core/` — Engine, Schemas, Persistence, Layout
- `models.py`: Pydantic v2 contracts for all 13 `VizType`s, `WindowGeometry`, `PresentVisualizationRequest`, `HudSettings` (`glass_opacity=0.58`), `VoiceSettings`, `VisualSettings`, `AgentSettings` (`provider`, `api_key`, `model`, `base_url`, `auto_project_hud`, `auto_speak_reply`, `show_startup_hud`, `show_system_hud`), `CircularScannerPayload` (includes optional `auto_close_ms`), and `CustomHudPayload` security validator (blocks `qwebchannel`, `octopusbridge`, `window.parent`, `window.top`, `file://`).
- `viz_manager.py`: Persistent HUD lifecycle (`create_or_replace`, `update_visualization` with `merge`/`append`/`replace`, `present_visualization` multi-panel spatial orchestrator, `minimize_all` calling `animated_hide()`/`animated_show()`, `close_visualization`, `arrange_workspace`). Triggers `VisualEngine` on up to 3 `information`/`research`/`comparison` panels per presentation.
- `layout_engine.py`: Resolves pixel, percentage (`x_pct`, `y_pct`, `w_pct`, `h_pct`), and 9-zone spatial coordinates (`center`, `top_center`, `top_left`, `top_right`, `left`, `right`, `bottom_left`, `bottom`, `bottom_right`) within screen `availableGeometry()` minus `commander_reserved_height=90`.
- `workspace_manager.py`: Central runtime registry holding references to `console_window`, `commander_window`, `system_stats_hud`, `voice_controller`, `visual_engine`, `agent_orchestrator`, `primary_browsers`, `extra_browsers`, and `settings`.
- `storage.py`: `StateStore` managing SQLite (`octopus_state.db`: `visualizations`, `search_history`, `bookmarks`, `app_settings`) plus legacy `layouts.json`, `data_url.json`, and `searches_list.csv`.
- `agent_orchestrator.py`: `AgentOrchestrator` powering direct questions from the `CommanderWindow` searchbar (and `ask_octopus_agent` MCP tool). Resolves backend in order: explicit `AgentSettings.provider` (`gemini`, `openai`, `ollama`, `mcp_only`) or `auto` (checks `GEMINI_API_KEY` / `GOOGLE_API_KEY`, `OPENAI_API_KEY`, local Ollama at `127.0.0.1:11434/api/tags`, else queues into thread-safe `pending_requests` for MCP pickup). Parses structured JSON HUD plans and dispatches `viz.present` + `voice.task_complete`.

### `octopus/bridge/` & `octopus/mcp_server/` — Cross-Thread & FastMCP
- `bridge/qt_bridge.py`: `GuiCommandBridge` (`dispatch_sync`, `dispatch_async`, signal tracking for MCP call telemetry).
- `mcp_server/server.py`: `McpServerRunner` hosting `FastMCP` via `uvicorn` on a daemon thread.
- `mcp_server/tools.py`: Registers **48 MCP tools**, **1 resource** (`octopus://presentation-capabilities`), and **1 prompt** (`autonomous_presentation_guide`):
  - **Orchestrator (1)**: `present_visualization`
  - **Projections (13)**: `show_information`, `show_circular_scanner` (supports `auto_close_ms`), `show_dashboard`, `show_chart`, `show_comparison`, `show_diagram`, `show_knowledge_graph`, `show_timeline`, `show_code`, `show_image_gallery`, `show_webpage`, `show_research`, `show_custom_hud`
  - **Lifecycle & Layout (6)**: `update_visualization`, `close_visualization`, `close_all_visualizations`, `list_visualizations`, `get_visualization_status`, `arrange_workspace`
  - **Telemetry & Alerts (6)**: `get_application_status`, `get_octopus_status`, `get_active_windows`, `get_agent_connection_status`, `get_system_information`, `notify_user`
  - **Voice Intelligence (6)**: `report_task_start`, `report_task_progress`, `announce_task_summary`, `speak_update`, `stop_voice`, `get_voice_status`
  - **Visual Engine (2)**: `evaluate_visual_context`, `get_visual_status`
  - **Agent Searchbar Queue (2)**: `get_pending_user_requests`, `ask_octopus_agent`
  - **Agent Intelligence & Inspection (12)**: `publish_agent_intent`, `publish_execution_plan`, `publish_context_selected`, `publish_context_updated`, `publish_tool_activity`, `publish_agent_finding`, `publish_agent_progress`, `publish_agent_error`, `publish_agent_completion`, `get_agent_activity_state`, `get_agent_context_state`, `get_agent_execution_plan`

### `octopus/viz/` & `octopus/assets/web/` — Holographic HUD Layer
- `viz/viz_window.py`:
  - `VisualizationWindow`: Chromeless translucent `QMainWindow` (`Qt.FramelessWindowHint`, `WA_TranslucentBackground`, optional `WindowTransparentForInput` click-through), hover-only micro-control strip (`_hover_bar`: drag grip, collapse, pin, maximize, close), **+15% hover area expansion** (`sqrt(1.15)` around center, clamped to screen), **`0.85` hover glass opacity** (`0.58` resting), `animated_show()` / `animated_hide()`, and `auto_close_ms` timer.
  - `_HoloGlassCanvas`: Renders **distinct architectural silhouettes per `viz_type`**:
    - `information` / `research`: 45° chamfered Stark dossier corners with cyan/mint/amber bevels.
    - `diagram` / `knowledge_graph`: Blueprint coordinate grid (`32px`) with dashed mint perimeter.
    - `chart` / `dashboard`: Telemetry scope with graduated top/left ruler ticks and amber border.
    - `comparison`: Split duel frame (cyan left edge, amber right edge).
    - `timeline`: Chrono-rail horizontal top/bottom tracks.
    - `code`: Matrix terminal frame with `#00FF91` left status stripe.
    - `circular_scanner`: Pure frameless SVG rings (no rectangular backing).
    - Also paints a soft, wide (`±58px`) 60 FPS sine-eased holographic scan-beam sweep (`trigger_scan`).
- `viz/web_server.py`: `LocalWebAssetServer` serving `octopus/assets/web` on `:8766` with `Cache-Control: no-store`.
- `viz/channel_adapter.py`: `VizChannelAdapter` for JS ↔ Qt `QWebChannel` ready/UI events.
- `assets/web/viz_shell.html`, `styles/hud.css`, `renderers/core.js`, and 12 renderers:
  - `hud.css`: `160px` wide slowly-gliding `.hud-scanline` (`14s`), `holoMaterialize` GPU transform reveal, `.hud-ripple` click rings, `body.hud-hovered` `0.85` darkening, `body[data-viz-type="..."]` per-type styling, `.gallery-card:hover img` `1.07x` zoom.
  - `renderers/circular_scanner.js`: `460×460` SVG viewBox, 60 degree ticks, double-bevel core with drop-shadow, `96×38` orbital telemetry pill pods with percentage progress bars (prevents text clipping).
  - `renderers/diagram.js`: Mermaid renderer with **mouse left-drag pan**, **cursor-centered scroll-wheel zoom** (`0.25x`–`5.0x`), and **double-click / `Fit` reset**.
  - `renderers/custom_hud.js`: Renders agent HTML/CSS/JS inside `<iframe sandbox="allow-scripts">` with strict CSP and zero desktop bridge access.

### `octopus/visual/` — Intelligent Image Retrieval & Gallery
- `visual_decision.py`: `VisualDecisionEngine` — returns `should_show_images=False` for pure code/syntax questions (`list vs tuple`, `recursion`, etc.) and `should_show_images=True` for products, landmarks, people, diagrams, science, and general non-code topics.
- `image_search.py`, `image_loader.py`, `image_cache.py`: Async image discovery, `http`/`https`-only validation, `noimageindex` robots check, canonical URL deduplication, LRU memory cache.
- `visual_engine.py`: Coordinates decision → background `QThreadPool` search → `ImageLoader` → registered `ImageGalleryWidget`s + optional voice announcement.
- `widgets/image_card.py`, `image_gallery.py`, `image_preview.py`, `source_attribution.py`: `ImageCardWidget` features HUD hover lock-on corner brackets, `◈ PREVIEW ↗` badge, and smooth `1.07x` thumbnail zoom; clicking opens `ImagePreviewDialog`.

### `octopus/voice/` — Bilingual J.A.R.V.I.S. Voice Engine
- `tts_engine.py`: `EdgeTTSEngine` (`edge_tts` synthesis on `QThread` + `QMediaPlayer` playback, Windows-safe temp MP3 cleanup). Default EN voice: `en-US-GuyNeural`; HI voice: `hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`.
- `speech_preparer.py`: Strips `<think>`/CoT, code blocks, markdown, URLs, and `[viz-...]` tags; detects English vs. Hindi/Hinglish (`detect_speech_language`).
- `speech_queue.py`: Priority queue (`LOW`, `MEDIUM`, `HIGH`, `FINAL`) with deduplication.
- `voice_controller.py`: `VoiceController` syncing HUD/MCP/task lifecycle events with `EdgeTTSEngine` and emitting `speaking_state_changed(bool, str)`.

### `octopus/ui/` — Desktop Windows & Theme
- `jarvis_startup_hud.py`:
  - `JarvisStartupHud` (`420×420`): Animated circular splash with 36-bar voice-reactive radial equalizer synced to startup speech; emits `finished` to reveal `CommanderWindow` + `JarvisSystemStatsHud`.
  - `JarvisVoiceHud` (`176×176`): Compact bottom-right circular HUD (`WA_ShowWithoutActivating`) that fades in whenever `VoiceController` speaks (suppressed during startup splash) and hides `450ms` after speech ends.
- `system_stats_hud.py`: `JarvisSystemStatsHud` (`228×228`) anchored top-right, draggable, interactive CPU/RAM/GPU/DSK orbital pods, polling live **CPU %** (`GetSystemTimes`), **RAM % & GB** (`GlobalMemoryStatusEx`), **GPU % & °C** (`nvidia-smi` async with `CREATE_NO_WINDOW`), and **Disk %** (`shutil.disk_usage`).
- `commander_window.py`: Bottom floating searchbar dock with `icons.py` vector icon buttons (`spark` Ask AI, `mic`, `globe` Web, `compass` Explore, `grid` Tile, `console`, `mute` Silence, `hide`). Pressing `Enter` calls `ask_agent()`.
- `nexus_console.py`: Futuristic `NexusConsoleWindow` with `_HoloBlueprintBackdrop`, live 60 FPS `_HoloConsoleCoreWidget` in the Command Deck hero, 7 workspace tabs (including `06 System && HUD` with `06E // J.A.R.V.I.S. AI AGENT ENGINE` & `06F // INFORMATION PREFERENCES & MODES`, and `07 AgentOps Live` 3-column cockpit), and filterable live stream dock. **Opening the Console automatically hides active floating HUDs & `JarvisSystemStatsHud`; closing (`×`) or minimizing restores them** (and hides rather than destroying Console when `CommanderWindow` is active).
- `icons.py`: Pure `QPainter` vector HUD icon generator (`make_hud_icon`).
- `theme.py`: `THEMES` (`jarvis_hud` default, `obsidian_neural`, `cyber_cyan`, `crimson_kernel`, `amber_breaker`) + `build_nexus_stylesheet()`.
- `notes_window.py`, `history_window.py`, `about_window.py`, `mdi_host_window.py`, `browser_window.py`, `chatgpt_window.py`, `hud_toast.py`, `intro_window.py`: All unified to `jarvis_hud` styling.

*(Root legacy files `intro.py`, `designer.py`, `head.py`, `notes.py`, `about.py`, `form_history.py`, `window4.py`, `researcher.py`, `main_test.py`, and `UML/*.ui` are retained for legacy/Qt Designer compatibility.)*

---

## 5. Development & Testing Commands (Windows PowerShell)

Use the project virtualenv Python (example path: `C:\Projects\Octopus v1.71\.venv\Scripts\python.exe`):

```powershell
# Run the application (Circular Startup HUD -> Bottom Floating Searchbar + Top-Left Telemetry)
& "C:\Projects\Octopus v1.71\.venv\Scripts\python.exe" main.py

# Run full pytest suite (35 tests; uses QT_QPA_PLATFORM=offscreen via tests/conftest.py)
& "C:\Projects\Octopus v1.71\.venv\Scripts\python.exe" -m pytest -v tests/
```

### Test Suite Coverage (`tests/`)
- `tests/test_mcp_roundtrip.py` — Thread-safe FastMCP HTTP round-trip
- `tests/test_ui_and_all_tools.py` — Local web asset server, UI instantiation, visualization MCP tools
- `tests/test_viz_engine.py` — URL/payload/sandbox validation, deep merge/append, SQLite persistence, `LayoutEngine`, `VisualizationManager`, `present_visualization`
- `tests/test_visual_integration.py` — `VisualDecisionEngine` scenarios, robots/URL validation, deduplication, cache, `VisualEngine`, `ImageGalleryWidget`
- `tests/test_voice_integration.py` — `VoiceSettings`, `SpeechQueue`, `SpeechPreparer` (EN/HI), `EdgeTTSEngine` cleanup/errors, `VoiceController`
- `tests/test_startup_and_agent_searchbar.py` — `AgentSettings`, `JarvisStartupHud` → `CommanderWindow`, `AgentOrchestrator` (LLM + MCP queue), `JarvisVoiceHud`, `diagram.js` pan/zoom & `auto_close_ms`, `+15%` hover expansion, `JarvisSystemStatsHud`, Console hide/restore HUDs, general-topic auto-images & sci-fi animations, HUD-styled windows & vector icons, `ImageCardWidget` hover focus, distinct HUD silhouettes, and futuristic `NexusConsoleWindow`
