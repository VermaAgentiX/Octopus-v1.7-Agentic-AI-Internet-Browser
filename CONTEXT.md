# VISION v1.72 — Visual Interface System for Information Orchestration Nexus (`CONTEXT.md`)

> **Read this file first.** It gives any AI coding agent or developer complete architectural, module, MCP, UI, visual, voice, and testing context without needing to scan the repository.

---

## What Changed in v1.73 / Architecture Redesign & Visual Intelligence Optimization (Handoff Summary)

- **Persistent Pooled FastMCP Proxy, Multi-Agent Session Registry & Auth Guard (`vision_mcp_stdio.py`, `vision/mcp_server/connection.py`, `session_registry.py`, `server.py`, `tools.py`)**:
  - Added `McpConnectionManager` pooling persistent FastMCP HTTP `Client` sessions (`lease()` exclusive checkout for concurrent safety, automatic single-retry disconnect recovery, per-tool duration metrics, and clean lifespan teardown) plus `PooledProxyProvider` / `PooledProxyTool` used by `vision_mcp_stdio.py` (reducing median per-call latency from `20.16 ms` to `5.82 ms`).
  - Pre-built the ASGI app inside `McpServerRunner.__init__` on the caller thread to prevent Python 3.11 import-lock deadlocks, wrapped it with `_VisionMcpAsgiGuard` (optional `VISION_MCP_TOKEN` Bearer auth `401`, `8 MB` body size limit `413`), and added `AgentSessionRegistry` emitting `agent.connected` / `agent.disconnected` events onto `EventBus`.
  - Added `batch_visualization_ops` MCP tool (**93 tools total**) for atomic single-round-trip `create`/`update`/`update_section`/`expand`/`collapse`/`pin`/`filter`/`switch_type`/`close`, and enriched `get_agent_connection_status` with live `sessions` and `tool_metrics`.
- **Event-Driven Coalescing, In-Place Native HUD Updates & Persistent WAL Storage (`qt_bridge.py`, `event_bus.py`, `handlers.py`, `agent_intelligence.py`, `execution_hud.py`, `terminal_hud.py`, `agent_performance_hud.py`, `hud_coordinator.py`, `storage.py`, `async_manager.py`, `image_search.py`, `agent_orchestrator.py`)**:
  - Extracted 45+ bridge handlers from `vision/app.py` into `vision/bridge/handlers.py` (keeping `_register_bridge_handlers` compatible); added `threading.RLock`, GUI-thread fast-path execution, and per-action latency metrics to `GuiCommandBridge`; added `correlation_id` and monotonic `seq` numbers to `EventBus`.
  - Implemented burst-aware coalescing (`15–25ms` flush timer + `terminal_entries_batched` + `flush_pending()`) in `AgentIntelligenceEngine`, in-place `step_id` widget updates in `ExecutionPlanHud`, O(1) batched list updates & lazy clipboard formatting in `LiveAgentTerminalHud`, and 1-second hardware polling throttle in `AgentPerformanceHud`.
  - Switched `StateStore` (`storage.py`) to a persistent thread-safe WAL `sqlite3.Connection`, routed `ImageSearchClient` (`image_search.py`) and `AgentOrchestrator` web searches through `AsyncManager` shared connection/thread pools, and added shutdown `RuntimeError` guards for Qt worker signals.
- **High-Performance Incremental Rendering, WebEngine Caching & Multi-Monitor Layout (`payload_diff.py`, `viz_manager.py`, `web_server.py`, `viz_window.py`, `browser_window.py`, `layout_engine.py`, `context_hud.py`, `image_cache.py`, `system_stats_hud.py`, `nexus_console.py`, JS renderers)**:
  - Added `compute_payload_diff` (`vision/core/payload_diff.py`) so `VisualizationManager.update_visualization` skips redundant versions/IPC on no-op patches and forwards `changed_keys`; added payload equality checks, scroll restoration, visibility-aware particle pause, and in-place DOM/Plotly/Mermaid updates across `core.js`, `chart.js`, `dashboard.js`, `diagram.js`, `information.js`, `agent_activity.js`, `terminal.js`, and `research.js` (reducing 30x incremental HUD update average latency from `4.40 ms` to `0.46 ms`).
  - Enabled tiered HTTP `Cache-Control` headers in `LocalWebAssetServer` (`immutable` 24h for `/vendor/`, `30s` for shells/renderers), added `32–48 MB` `MemoryHttpCache` shared `QWebEngineProfile`s for both `VisualizationWindow` and `BrowserWindow`, fixed WebEngine/timer cleanup in `closeEvent`, added TTL caching & re-entrancy protection to `BrowserWindow.extract_page_snapshot`, paused `NexusConsoleWindow` and `JarvisSystemStatsHud` polling timers while hidden, added multi-monitor bounds + 0.5s cache in `LayoutEngine`, routed `ContextExplorerHud` source links to HUD-scoped `BrowserWindow` tabs, and tracked duplicate image URL aliases in `ImageCache`.

---

## What Changed in v1.72 / Neural Command Center & Browser HUD Upgrade (Handoff Summary)

- **Hover-Only Tabbed Searchbar Summary Panel, Always-on-Top Bar & Hover-Topmost Browser HUD (`commander_window.py`, `bottom_searchbar.py`, `base_hud.py`, `hud_coordinator.py`, `browser_window.py`, `viz_window.py`, `workspace_manager.py`)**:
  - Updated `BottomSearchBarWidget.output_drawer` to reveal **only** on hover over the bottom searchbar or summary panel (`set_hovered`, `260ms` leave debounce), with `QPropertyAnimation` downward collapse (`maximumHeight` → `0`, `190ms` `OutCubic`) on `Hide` (`Window -> Hide Summary Panel` or drawer `Hide`) or hover exit.
  - Added `BaseHoloHud.set_embedded_mode(True)` and `HudCoordinator.set_tab_host()` so `AgentIntentHud`, `AgentPerformanceHud`, `LiveAgentTerminalHud`, `ContextExplorerHud`, and `AgentNeuralGraphHud` render as tabs (`Intent`, `Agent Performance`, `Terminal`, `Context`, `Neural Graph`) inside `drawer_tabs`, moved `tool_list` into a dedicated `Tools` tab (keeping `Summary` clean), suppressed floating `CommandHud` when `CommanderWindow` is active, bounded `error_scroll` (`max-height: 92px`), and dynamically sized `response_view` via `_sync_tab_size_policies()` and `_summary_content_height()`.
  - Enforced always-on-top z-order on `CommanderWindow` (`_ensure_topmost()`, `raise_active()`, Win32 `SetWindowPos` `HWND_TOPMOST` with `SWP_NOACTIVATE`) and elevated hovered `BrowserWindow` instances above other windows (`_set_win32_topmost`, `raise_()`).
- **Empty-Space-First & Overlay HUD Placement (`layout_engine.py`, `viz_manager.py`)**:
  - Added `LayoutEngine.find_empty_area_rect()` and `compute_overlay_geometry()` inside `resolve_spatial_geometry()`, and removed automatic grid re-tiling from `VisualizationManager.create_or_replace()` so existing HUDs keep their positions and new HUDs fill empty screen space first or layer cleanly as staggered overlays when full.
- **Visual Query Prefix Stripping & Relevance Fixes (`visual_decision.py`, `image_search.py`)**:
  - Added `_HUD_PREFIX_NOISE_RE` (`J.A.R.V.I.S.`, `VISION`, `AGENT`, etc.) and `_extract_corrected_subject()` in `visual_decision.py`, fixed empty-token relevance scoring (`0.0` instead of `1.0`), collapsed dotted acronyms, and scored candidates per query in `image_search.py`.
- **Repository Cleanup**: Removed unused v1.0 Qt Designer files (`designer.py`, `notes.py`, `about.py`, `window4.py`, `researcher.py`, `resource_rc.py`, `UML/`), pre-rebrand leftovers (`Octopus v1.71.rar`, `octopus_state.db`), and scratch scripts.

- **Native Antigravity CLI (`agy`) Integration (`vision/providers/antigravity/`, `vision/ui/widgets/`, `commander_window.py`, `agent_orchestrator.py`, `models.py`, `settings_page.py`, `app.py`)**:
  - Added `vision/providers/antigravity/` (`cli_manager.py`, `auth_manager.py`, `model_manager.py`, `streaming.py`, `agent_controller.py`) supporting automatic Windows/`PATH` `agy` detection, `agy login --status` / browser `agy login` / `agy logout`, dynamic `agy models` discovery with medium-model default & graceful fallback, verified `agy --output-format stream-json` NDJSON streaming, structured tool-event separation, permission-error guidance (without `--dangerously-skip-permissions`), cancellation, and `--conversation <id>` continuity.
  - Integrated `BottomSearchBarWidget` into `CommanderWindow` (provider + model comboboxes, `Connect Antigravity` / `Disconnect` / account identity, `Ready`/`Thinking`/`Executing Tools`/`Completed`/`Failed`/`Cancelled` status, tool activity list, error banner, and collapsible/expandable streaming Markdown output drawer) and `AntigravitySettingsWidget` into `HudSettingsPage`.
  - Extended `AgentSettings` with `antigravity_model`, `antigravity_conversation_id`, and `antigravity_timeout_sec`; wired `AgentOrchestrator` to skip redundant `auto_project_hud` overlays when `agy` directly invokes VISION visualization MCP tools.
  - Added `tests/test_antigravity_cli_integration.py` (7 tests covering all CLI, auth, model, streaming, MCP tool, error, cancellation, and UI flows).
- **Source-Aware Visual Intelligence & First-Class Browser HUD (`models.py`, `viz_manager.py`, `workspace_manager.py`, `browser_window.py`, `viz_window.py`, `core.js`, `hud/`, `mcp_server/tools.py`, `agent_orchestrator.py`, `contextual_knowledge.py`)**:
  - Enriched `SourceLink` and added `sources` + item-level `source_url` across all relevant HUD payloads (`validate_viz_payload` normalizes/deduplicates `sources` across all supported `VizType`s).
  - Clicking any source reference in WebEngine HUDs (`core.js` `VisionViz.openSourceUrl` / `_VizWebPage`) or Native HUDs (`BaseHoloHud.source_clicked`, `SourceCardWidget`, `SourceAttributionWidget`, `HudCoordinator`) routes to `VisualizationManager.open_source_in_browser(...)`, opening the exact URL inside VISION's existing unfrozen Multi-Search `BrowserWindow` (or creating/reusing `multisearch-browser`).
  - Added 4 FastMCP Browser HUD tools (`open_source_in_browser`, `control_browser_hud`, `launch_multi_search`, `get_browser_state`, bringing total to **91 tools**) and propagated retrieved `sources` through `AgentOrchestrator` and `ContextualKnowledgeEngine`.
  - Added `tests/test_source_aware_browser_hud.py` (**73 tests** passing across `tests/`).
- **Neural Command Center Console Redesign (`vision/ui/nexus_console.py`, `console_shell.py`, `command_palette.py`, `console_components.py`, `console_pages/`, `theme.py`, `icons.py`)**:
  - Replaced the 2,990-line monolithic console with a modular shell (`NavigationSidebar`, `GlobalCommandBar`, `ActivityDrawer`, `Ctrl+K` `CommandPaletteDialog`), centralized design tokens/QSS (`ThemeSpec` in `theme.py`), reusable component library (`console_components.py`), and 8 purpose-built pages (`overview_page.py`, `visualizations_page.py`, `multisearch_page.py`, `research_page.py`, `agentops_page.py`, `mcp_page.py`, `system_monitor_page.py`, `settings_page.py`).
  - Added `get_search_history_records` and `delete_search_history_item` to `StateStore` (`vision/core/storage.py`) and persisted sidebar collapse & activity drawer open/width state.
- **J.A.R.V.I.S. Holographic Browser HUD & Multi-Webpage Tool (`vision/ui/browser_window.py`, `viz/viz_window.py`, `core/viz_manager.py`, `core/layout_engine.py`, `mcp_server/tools.py`, `app.py`)**:
  - Upgraded `BrowserWindow` (used by Multi-Search and `show_webpage` / `show_webpages`) to a frameless translucent J.A.R.V.I.S. HUD using `_HoloGlassCanvas(viz_type="webpage")` with chamfered corners, hover illumination, scanline sweep, drag/8-edge resize, opacity cycling, collapse/pin/maximize/close controls, and live `HudSettings` sync.
  - Added `show_webpages` FastMCP tool (`viz.show_webpages` bridge handler, `VisualizationManager.show_webpages`) so agents can project and tile multiple live Browser HUDs in a single call.
- **Contextual Intelligence & Autonomous Knowledge Exploration Engine (`vision/core/contextual_knowledge.py`)**:
  - Added `ContextualKnowledgeEngine`, `KnowledgeDomainClassifier` (19 domains), `KnowledgeCoveragePlanner`, `KnowledgeDependencyResolver`, `KnowledgePriorityScorer` (delegating to `InformationPreferenceEngine`), `KnowledgeRelationshipBuilder`, and `KnowledgeBriefingGenerator` (6-layer briefing + non-redundant multi-HUD spatial `hud_plan` + 3-level progressive disclosure).
  - Upgraded `IntentRouter` (`vision/core/intent_router.py`) with `learning_intent`, `needs_knowledge_briefing`, and `subject` extraction so broad exploratory queries (`"What is a DC motor?"`, `"What is a tree?"`, `"Teach me..."`) trigger multi-HUD knowledge briefings while focused/calculation/code/visual queries stay concise.
  - Added 5 FastMCP tools (`plan_contextual_knowledge`, `get_knowledge_briefing`, `expand_knowledge_dimension`, `explore_related_concept`, `get_knowledge_coverage`) and `knowledge.*` bridge handlers (`vision/mcp_server/tools.py`, `vision/app.py`), upgraded `AUTONOMOUS_AGENT_INSTRUCTIONS`, `vision://presentation-capabilities`, and `autonomous_presentation_guide`.
  - Upgraded `information.js` (L1/L2/L3 progressive depth toggle, density-aware reveal, clickable dimension `OPEN HUD ↗`, and next-question exploration), `knowledge_graph.js` (intelligent hierarchical/radial/clustered/force layout engine, measured wrapped node cards, AABB bounding-box label-collision solver, 3-level semantic cluster expansion/collapse, edge bundling & relation styling, full-graph search, node isolation, debounced `ResizeObserver`, and node inspector actions), `VisualizationManager._on_viz_ui_event`, and `AgentOrchestrator`.
  - Added 6 Knowledge Graph MCP tools (`expand_knowledge_cluster`, `collapse_knowledge_cluster`, `focus_knowledge_node`, `search_knowledge_nodes`, `filter_knowledge_graph`, `get_knowledge_graph_state`) and enriched `GraphNode` / `GraphEdge` / `KnowledgeGraphPayload` schemas (`models.py`).
- **Developer Mode Default & Migration**: `InformationPreferences.presentation_mode` now defaults to `"developer"` (`models.py`), `NexusConsoleWindow` reflects Developer Mode on startup, and `StateStore.load_info_preferences()` migrates existing v1.71 databases (`info_preferences_migration_version = 2`) while preserving user toggles (`animations_enabled`, `auto_arrange_spatial`, etc.) and subsequent switches to `focus` or `balanced`.
- **Expanded from 13 to 33 Visualization Types (`ALL_VIZ_TYPES`)**:
  - **Agent Intelligence (7)**: `agent_intent`, `execution_plan`, `agent_activity`, `context_explorer`, `agent_neural_graph`, `terminal`, `agent_performance`.
  - **Developer & Engineering (7)**: `api_explorer`, `database_explorer`, `file_explorer`, `code_diff`, `debugger`, `architecture_map`, `network_monitor`.
  - **Data & Information (6)**: `data_table`, `geospatial_map`, `workflow_simulator`, `document_viewer`, `media_inspector`, `decision_matrix`.
  - All 20 have Pydantic schemas with automatic secret/credential redaction (`models.py`), `VisualizationRegistry` descriptors, `DataValidator` & `InformationPresentationEngine` support, `HUDPresentationRouter` routing, and interactive JS renderers in `vision/assets/web/renderers/`.
- **Mechanical Hover Expansion & Adaptive Density (`COMPACT → EXPANDED → MAXIMIZED`)**:
  - Implemented across both `VisualizationWindow` (`viz/viz_window.py`) and `BaseHoloHud` / `ResearchHud` (`hud/base_hud.py`, `hud/research_hud.py`) plus `VisionViz.setDensity(...)` (`core.js`, `hud.css`).
  - `LayoutEngine.compute_hover_expansion_rect(...)` avoids overlapping pinned/priority sibling HUDs via `peer_rects_provider`.
  - Includes `280ms` hover-exit delay, `_is_interaction_locked()` (blocks collapse while dragging, resizing, in menus, or focused inputs), `_is_hover_animating` re-entrancy guard, and `low_gpu_mode` bypass.
- **FastMCP Integration (91 Tools Total)**:
  - Added 20 typed `show_*` tools + `show_webpages` + `open_source_in_browser`, `control_browser_hud`, `launch_multi_search`, `get_browser_state` + `expand_visualization`, `collapse_visualization`, `pin_visualization`, `switch_visualization_type`, `update_visualization_section`, `filter_visualization`, and `get_presentation_capabilities` (`mcp_server/tools.py`, `app.py` bridge handlers `viz.expand`, `viz.filter`, `viz.update_section`, `viz.switch_type`, `viz.capabilities`, `viz.show_webpages`, `browser.*`), plus 11 contextual knowledge & knowledge graph tools.
- **Tests (`tests/test_v172_overhaul.py`, `tests/test_contextual_knowledge.py`, `tests/test_knowledge_graph_overhaul.py`, `tests/test_console_redesign.py`, `tests/test_source_aware_browser_hud.py`, `tests/test_antigravity_cli_integration.py`, `tests/test_visual_integration.py`, `tests/test_layout_fitting.py`, `tests/test_startup_and_agent_searchbar.py`)**: **95 tests** in `tests/` (with 32 MB `MemoryHttpCache` on shared `QWebEngineProfile`, selective vendor JS loading in `viz_shell.html`, and timer/animation cleanup on close).
- **Visual Search & Page-Aware Image Extraction (`models.py`, `viz_manager.py`, `visual_decision.py`, `image_search.py`, `image_preview.py`, `settings_page.py`)**: Raised `VisualSettings.max_images` default to `7` (range `1–10`), stripped HUD subheader/suffix noise in `_clean_query_phrase()`, and propagated `entities` (`facts` + `tags`) and `page_urls` (`sources`) from `VisualizationManager` into `VisualEngine.process_request(...)`.
- **Circular Scanner HUD Polish (`viz_window.py`, `hud.css`, `circular_scanner.js`)**:
  - Disabled WebEngine scrollbars (`ShowScrollBars=False`) and hid CSS scrollbars in `body.circular-mode`.
  - Centered `_pill_wrap` in `_top_bar`, upgraded SVG `viewBox` to `520×520` (`cx=260, cy=260`), added radial metric progress arcs, dynamically sized orbital pods, 2-line `core_subtitle` wrapping, and hover/click `.scanner-detail-bar` telemetry inspection.

---

## 1. Project Overview & Tech Stack

**VISION** is a **J.A.R.V.I.S.-style Agentic Spatial Visual Intelligence & Multi-Search Desktop Platform** for Windows.

- **GUI & Web Rendering**: `PySide6` (`>=6.7.1`) + `Qt WebEngine` + `QWebChannel` + `QtMultimedia`
- **Agent Protocol**: `fastmcp` (`>=2.0.0`, Streamable HTTP + optional stdio proxy) + `uvicorn` + `httpx`
- **Validation & Persistence**: `pydantic` (`>=2.7.0`) v2 + `sqlite3` (`vision_state.db`) + legacy CSV/JSON adapters
- **Voice Intelligence**: `edge-tts` (`>=7.0.0`, bilingual English + Hindi neural voices), `SpeechRecognition`
- **Visual Libraries (Bundled Offline)**: `plotly.min.js`, `mermaid.min.js`, `cytoscape.min.js`, `highlight.min.js`, `marked.min.js`, `purify.min.js`, `qwebchannel.js`
- **Tests**: `pytest` (`>=8.0.0`) — **103 tests** in `tests/` (covering all 33 `VizType`s, 93 MCP tools, pooled proxy/connection recovery, Bearer auth/size guards, batch ops, event coalescing, incremental rendering, Antigravity CLI, contextual knowledge, knowledge graph, console redesign, source-aware browser HUDs, visual search, and voice integration)

---

## 2. Entry Points & Startup Flow

| Entry / Flag | Behavior | File |
|---|---|---|
| `python main.py` (default) | Shows `JarvisStartupHud` (`420×420` animated circular splash + startup Edge TTS greeting), then closes splash and reveals bottom floating `CommanderWindow` + top-left `JarvisSystemStatsHud` (`228×228`). `NexusConsoleWindow` is instantiated **hidden** and opens on demand via the Console icon. | `main.py`, `vision/app.py` |
| `--hud` | Launches directly into floating `CommanderWindow` without splash. | `vision/app.py` |
| `--console` | Launches directly into visible `NexusConsoleWindow`. | `vision/app.py` |
| `--legacy` | Launches legacy `IntroWindow`. | `vision/app.py` |
| `python vision_mcp_stdio.py` | Optional stdio-to-HTTP FastMCP proxy forwarding to `VISION_MCP_URL` (default `http://127.0.0.1:8765/mcp`). | `vision_mcp_stdio.py` |

### Default Network Ports & Env Overrides (`vision/config.py`)
- **FastMCP HTTP Server**: `127.0.0.1:8765/mcp` (`VISION_MCP_HOST`, `VISION_MCP_PORT`, `VISION_MCP_TOKEN`, `VISION_CMD_TIMEOUT=15.0`)
- **Local Static Web Assets**: `127.0.0.1:8766` (`VISION_WEB_PORT`, falls back to ephemeral port if occupied)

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
   ├──► StateStore (SQLite vision_state.db)
   └──► VisualizationWindow (Frameless translucent QMainWindow + QWebEngineView)
           └──► QWebChannel <-> LocalWebAssetServer (:8766) <-> viz_shell.html + JS renderers
```

### Critical Thread & Qt Rules
1. **Strict GUI Thread Isolation**: All Qt widget operations MUST run on the Qt main thread via `GuiCommandBridge`. Never mutate widgets from `uvicorn` or worker threads.
2. **Shared WebEngine Profile**: All `VisualizationWindow` instances share one off-the-record `QWebEngineProfile` (`_get_shared_viz_profile()`) with `LocalContentCanAccessRemoteUrls=False` and `JavascriptCanAccessClipboard=False`.
3. **Never Animate `b"geometry"` on `QWebEngineView` During Show/Hide**: Resizing a translucent Chromium viewport on every frame causes severe stutter. Use `windowOpacity` (`QPropertyAnimation`) on Qt + GPU-composited CSS `transform`/`opacity` (`holoMaterialize`) inside `hud.css`. Keep `_geo_anim` strictly for hover expansion (`OutCubic`, `190ms`) using `LayoutEngine.compute_hover_expansion_rect(...)` and skip it when `low_gpu_mode=True` or `QT_QPA_PLATFORM=offscreen`.
4. **Offscreen Tests**: Under `QT_QPA_PLATFORM=offscreen` (configured in `tests/conftest.py`), skip wall-clock fade/scan timers so tests complete deterministically and quickly.

---

## 4. Complete Module Map

### `vision/core/` — Engine, Schemas, Persistence, Layout
- `models.py`: Pydantic v2 contracts for all **33 `VizType`s** (`ALL_VIZ_TYPES`), `DensityState` (`compact`/`expanded`/`maximized`), `InformationPreferences` (`presentation_mode="developer"` default), `WindowGeometry`, `PresentVisualizationRequest`, `HudSettings` (`glass_opacity=0.58`), `VoiceSettings`, `VisualSettings`, `AgentSettings`, `CircularScannerPayload` (includes optional `auto_close_ms`), `CustomHudPayload` security validator, and secret redaction for developer/DB/terminal/API payloads.
- `viz_manager.py`: Persistent HUD lifecycle (`create_or_replace`, `update_visualization`, `set_density_state`, `filter_visualization`, `update_section`, `switch_viz_type`, `present_visualization`, `minimize_all`, `close_visualization`, `arrange_workspace`) and sibling rect provider for hover collision avoidance.
- `layout_engine.py`: Resolves pixel, percentage, 9-zone spatial coordinates, and `compute_hover_expansion_rect(...)` collision-avoiding hover geometry within screen `availableGeometry()` minus `commander_reserved_height=90`.
- `workspace_manager.py`: Central runtime registry holding references to `console_window`, `commander_window`, `system_stats_hud`, `voice_controller`, `visual_engine`, `agent_orchestrator`, `primary_browsers`, `extra_browsers`, and `settings`.
- `storage.py`: `StateStore` managing SQLite (`vision_state.db`: `visualizations`, `search_history`, `bookmarks`, `app_settings` + `INFO_PREFS_MIGRATION_VERSION=2` migration) plus legacy `layouts.json`, `data_url.json`, and `searches_list.csv`.
- `agent_orchestrator.py`: `AgentOrchestrator` powering direct questions from the `CommanderWindow` searchbar (and `ask_vision_agent` MCP tool). Resolves backend in order: explicit `AgentSettings.provider` (`gemini`, `openai`, `ollama`, `mcp_only`) or `auto` (checks `GEMINI_API_KEY` / `GOOGLE_API_KEY`, `OPENAI_API_KEY`, local Ollama at `127.0.0.1:11434/api/tags`, else queues into thread-safe `pending_requests` for MCP pickup). Parses structured JSON HUD plans and dispatches `viz.present` + `voice.task_complete`.

### `vision/providers/antigravity/` — Native Antigravity CLI (`agy`) Backend
- `cli_manager.py`: Locates `agy` across `PATH` and Windows install directories; executes non-shell argument lists with separated `stdout`/`stderr` and `CREATE_NO_WINDOW`.
- `auth_manager.py`: Browser OAuth via `agy login`, status verification via `agy login --status`, account extraction, and `agy logout`.
- `model_manager.py`: Dynamic model discovery via `agy models`, model ID validation, medium-model defaults, and fallback handling.
- `streaming.py`: Verified NDJSON parser for `agy --output-format stream-json` (`init`, `step_update`, `result`) and tool permission guidance.
- `agent_controller.py`: Non-blocking streaming execution, cancellation, `--conversation` session continuity, and VISION MCP viz tool tracking.

### `vision/bridge/` & `vision/mcp_server/` — Cross-Thread & FastMCP
- `bridge/qt_bridge.py`: `GuiCommandBridge` (`dispatch_sync`, `dispatch_async`, GUI-thread fast-path, `metrics_snapshot()` per-action timing).
- `bridge/handlers.py`: Modularized registration (`register_bridge_handlers`) of 45+ main-thread MCP/worker actions extracted from `vision/app.py`.
- `mcp_server/connection.py` & `mcp_server/session_registry.py`: `McpConnectionManager` (persistent FastMCP HTTP session pool, disconnect recovery, per-tool duration telemetry), `PooledProxyProvider`, and `AgentSessionRegistry` (`agent.connected`/`agent.disconnected` events).
- `mcp_server/server.py`: `McpServerRunner` hosting `FastMCP` via `uvicorn` on a daemon thread (pre-built ASGI app with optional `VISION_MCP_TOKEN` Bearer auth `401` and `8 MB` body limit `413`).
- `mcp_server/tools.py`: Registers **93 MCP tools**, **1 resource** (`vision://presentation-capabilities`), and **1 prompt** (`autonomous_presentation_guide`):
  - **Orchestrator & Capabilities (2)**: `present_visualization`, `get_presentation_capabilities`
  - **Core & Browser Projections (18)**: `show_information`, `show_circular_scanner`, `show_dashboard`, `show_chart`, `show_comparison`, `show_diagram`, `show_knowledge_graph`, `show_timeline`, `show_code`, `show_image_gallery`, `show_webpage`, `show_webpages`, `open_source_in_browser`, `control_browser_hud`, `launch_multi_search`, `get_browser_state`, `show_research`, `show_custom_hud`
  - **Agent Intelligence Projections (7)**: `show_agent_intent`, `show_execution_plan`, `show_agent_activity`, `show_context_explorer`, `show_agent_neural_graph`, `show_terminal`, `show_agent_performance`
  - **Developer & Data Projections (13)**: `show_api_explorer`, `show_database_explorer`, `show_file_explorer`, `show_code_diff`, `show_debugger`, `show_architecture_map`, `show_network_monitor`, `show_data_table`, `show_geospatial_map`, `show_workflow_simulator`, `show_document_viewer`, `show_media_inspector`, `show_decision_matrix`
  - **Lifecycle, Density, Batch & Filter (13)**: `batch_visualization_ops`, `update_visualization`, `update_visualization_section`, `expand_visualization`, `collapse_visualization`, `pin_visualization`, `switch_visualization_type`, `filter_visualization`, `close_visualization`, `close_all_visualizations`, `list_visualizations`, `get_visualization_status`, `arrange_workspace`
  - **Contextual Knowledge & Knowledge Graph (11)**: `plan_contextual_knowledge`, `get_knowledge_briefing`, `expand_knowledge_dimension`, `explore_related_concept`, `get_knowledge_coverage`, `expand_knowledge_cluster`, `collapse_knowledge_cluster`, `focus_knowledge_node`, `search_knowledge_nodes`, `filter_knowledge_graph`, `get_knowledge_graph_state`
  - **Telemetry & Alerts (6)**: `get_application_status`, `get_vision_status`, `get_active_windows`, `get_agent_connection_status`, `get_system_information`, `notify_user`
  - **Voice Intelligence (6)**: `report_task_start`, `report_task_progress`, `announce_task_summary`, `speak_update`, `stop_voice`, `get_voice_status`
  - **Visual Engine (2)**: `evaluate_visual_context`, `get_visual_status`
  - **Agent Searchbar Queue (2)**: `get_pending_user_requests`, `ask_vision_agent`
  - **Agent Intelligence Reporting & Inspection (12)**: `publish_agent_intent`, `publish_execution_plan`, `publish_context_selected`, `publish_context_updated`, `publish_tool_activity`, `publish_agent_finding`, `publish_agent_progress`, `publish_agent_error`, `publish_agent_completion`, `get_agent_activity_state`, `get_agent_context_state`, `get_agent_execution_plan`

### `vision/viz/` & `vision/assets/web/` — Holographic HUD Layer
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
- `viz/web_server.py`: `LocalWebAssetServer` serving `vision/assets/web` on `:8766` with immutable caching for `/vendor/` libraries and short-TTL caching for HUD renderers.
- `viz/channel_adapter.py`: `VizChannelAdapter` for JS ↔ Qt `QWebChannel` ready/UI events.
- `assets/web/viz_shell.html`, `styles/hud.css`, `renderers/core.js`, and 12 renderers:
  - `hud.css`: `160px` wide slowly-gliding `.hud-scanline` (`14s`), `holoMaterialize` GPU transform reveal, `.hud-ripple` click rings, `body.hud-hovered` `0.85` darkening, `body[data-viz-type="..."]` per-type styling, `.gallery-card:hover img` `1.07x` zoom.
  - `renderers/circular_scanner.js`: `520×520` SVG viewBox (`cx=260, cy=260`), 60 degree ticks, double-bevel core with drop-shadow & 2-line wrapped subtitle, concentric radial metric progress arcs, dynamically sized orbital telemetry pods (`108–144px × 42px`), and hover/click `.scanner-detail-bar` inspector.
  - `renderers/diagram.js`: Mermaid renderer with **mouse left-drag pan**, **cursor-centered scroll-wheel zoom** (`0.25x`–`5.0x`), and **double-click / `Fit` reset**.
  - `renderers/custom_hud.js`: Renders agent HTML/CSS/JS inside `<iframe sandbox="allow-scripts">` with strict CSP and zero desktop bridge access.

### `vision/visual/` — Intelligent Image Retrieval & Gallery
- `visual_decision.py`: `VisualDecisionEngine` — returns `should_show_images=False` for pure code/syntax questions (`list vs tuple`, `recursion`, etc.) and `should_show_images=True` for products, landmarks, people, diagrams, science, and general non-code topics.
- `image_search.py`, `image_loader.py`, `image_cache.py`: Async image discovery, `http`/`https`-only validation, `noimageindex` robots check, canonical URL deduplication, LRU memory cache.
- `visual_engine.py`: Coordinates decision → background `QThreadPool` search → `ImageLoader` → registered `ImageGalleryWidget`s + optional voice announcement.
- `widgets/image_card.py`, `image_gallery.py`, `image_preview.py`, `source_attribution.py`: `ImageCardWidget` features HUD hover lock-on corner brackets, `◈ PREVIEW ↗` badge, and smooth `1.07x` thumbnail zoom; clicking opens `ImagePreviewDialog`.

### `vision/voice/` — Bilingual J.A.R.V.I.S. Voice Engine
- `tts_engine.py`: `EdgeTTSEngine` (`edge_tts` synthesis on `QThread` + `QMediaPlayer` playback, Windows-safe temp MP3 cleanup). Default EN voice: `en-US-GuyNeural`; HI voice: `hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`.
- `speech_preparer.py`: Strips `<think>`/CoT, code blocks, markdown, URLs, and `[viz-...]` tags; detects English vs. Hindi/Hinglish (`detect_speech_language`).
- `speech_queue.py`: Priority queue (`LOW`, `MEDIUM`, `HIGH`, `FINAL`) with deduplication.
- `voice_controller.py`: `VoiceController` syncing HUD/MCP/task lifecycle events with `EdgeTTSEngine` and emitting `speaking_state_changed(bool, str)`.

### `vision/ui/` — Desktop Windows & Theme
- `jarvis_startup_hud.py`:
  - `JarvisStartupHud` (`420×420`): Animated circular splash with 36-bar voice-reactive radial equalizer synced to startup speech; emits `finished` to reveal `CommanderWindow` + `JarvisSystemStatsHud`.
  - `JarvisVoiceHud` (`176×176`): Compact bottom-right circular HUD (`WA_ShowWithoutActivating`) that fades in whenever `VoiceController` speaks (suppressed during startup splash) and hides `450ms` after speech ends.
- `system_stats_hud.py`: `JarvisSystemStatsHud` (`228×228`) anchored top-right, draggable, interactive CPU/RAM/GPU/DSK orbital pods, polling live **CPU %** (`GetSystemTimes`), **RAM % & GB** (`GlobalMemoryStatusEx`), **GPU % & °C** (`nvidia-smi` async with `CREATE_NO_WINDOW`), and **Disk %** (`shutil.disk_usage`).
- `commander_window.py`: Bottom floating searchbar dock embedding `BottomSearchBarWidget` (`vision/ui/widgets/bottom_searchbar.py`) for Antigravity/provider/model selection, browser OAuth auth status, live streaming & tool activity drawer, plus `icons.py` vector icon buttons (`spark` Ask AI, `mic`, `globe` Web, `compass` Explore, `grid` Tile, `console`, `mute` Silence, `hide`). Pressing `Enter` calls `ask_agent()`.
- `widgets/antigravity_settings.py`: Console Settings card embedded in `vision/ui/console_pages/settings_page.py` for Antigravity CLI auth, model selection, timeout, and conversation reset.
- `nexus_console.py`: Futuristic `NexusConsoleWindow` with `_HoloBlueprintBackdrop`, live 60 FPS `_HoloConsoleCoreWidget` in the Command Deck hero, 7 workspace tabs (including `06 System && HUD` with `06E // J.A.R.V.I.S. AI AGENT ENGINE` & `06F // INFORMATION PREFERENCES & MODES`, and `07 AgentOps Live` 3-column cockpit), and filterable live stream dock. **Opening the Console automatically hides active floating HUDs & `JarvisSystemStatsHud`; closing (`×`) or minimizing restores them** (and hides rather than destroying Console when `CommanderWindow` is active).
- `icons.py`: Pure `QPainter` vector HUD icon generator (`make_hud_icon`).
- `theme.py`: `THEMES` (`jarvis_hud` default, `obsidian_neural`, `cyber_cyan`, `crimson_kernel`, `amber_breaker`) + `build_nexus_stylesheet()`.
- `notes_window.py`, `history_window.py`, `about_window.py`, `mdi_host_window.py`, `browser_window.py`, `chatgpt_window.py`, `hud_toast.py`, `intro_window.py`: All unified to `jarvis_hud` styling.

*(Root legacy modules `intro.py`, `intro_responsive.py`, `head.py`, `form_history.py`, `tester.py`, and `main_test.py` are retained because `vision/ui/` actively imports or launches them.)*

---

## 5. Development & Testing Commands (Windows PowerShell)

Use the project virtualenv Python (example path: `C:\Projects\VISION v1.71\.venv\Scripts\python.exe`):

```powershell
# Run the application (Circular Startup HUD -> Bottom Floating Searchbar + Top-Left Telemetry)
& "C:\Projects\VISION v1.71\.venv\Scripts\python.exe" main.py

- **Run full pytest suite (103 tests; uses `QT_QPA_PLATFORM=offscreen` via `tests/conftest.py`)**
```powershell
& "C:\Projects\VISION v1.71\.venv\Scripts\python.exe" -m pytest -v tests/
```

### Test Suite Coverage (`tests/`)
- `tests/test_architecture_optimization.py` — Persistent `McpConnectionManager` pooling/concurrency/recovery, stdio proxy 93-tool parity, `batch_visualization_ops`, `VISION_MCP_TOKEN` Bearer auth & `413` payload guard, `payload_diff` no-op suppression, `GuiCommandBridge` fast-path & metrics, `AgentIntelligenceEngine` burst coalescing & `ExecutionPlanHud` in-place reuse, `ContextExplorerHud` browser routing, `ImageCache` alias dedup, multi-monitor `LayoutEngine`, and persistent WAL `StateStore`
- `tests/test_antigravity_cli_integration.py` — Antigravity CLI detection, `agy login`/`logout`/`--status`, dynamic `agy models`, NDJSON tool vs. text separation, `BottomSearchBarWidget` + `CommanderWindow` streaming/MCP/continuation, `AntigravitySettingsWidget`, permission error visibility, and cancellation
- `tests/test_v172_overhaul.py` — Developer Mode default & migration, all 33 `VizType` schemas & secret redaction, 20 new JS renderers, priority routing, hover expansion + delay + interaction lock + collision avoidance + `low_gpu_mode`, FastMCP round-trip for all 20 new tools & HUD controls, and benchmarks
- `tests/test_agent_intelligence_and_preferences.py` — `AgentIntelligenceEngine`, `InformationPreferenceEngine`, `HudCoordinator`, Console AgentOps, and intelligence MCP round-trip
- `tests/test_overhaul_performance_and_huds.py` — Intent/HUD routing, `DataValidator`, context compaction, search deduplication, streaming/cancellation, 9 native HUDs + profiler, voice sync
- `tests/test_mcp_roundtrip.py` — Thread-safe FastMCP HTTP round-trip
- `tests/test_ui_and_all_tools.py` — Local web asset server, UI instantiation, visualization MCP tools
- `tests/test_viz_engine.py` — URL/payload/sandbox validation, deep merge/append, SQLite persistence, `LayoutEngine`, `VisualizationManager`, `present_visualization`
- `tests/test_visual_integration.py` — `VisualDecisionEngine` scenarios, robots/URL validation, deduplication, cache, `VisualEngine`, `ImageGalleryWidget`
- `tests/test_voice_integration.py` — `VoiceSettings`, `SpeechQueue`, `SpeechPreparer` (EN/HI), `EdgeTTSEngine` cleanup/errors, `VoiceController`
- `tests/test_startup_and_agent_searchbar.py` — `AgentSettings`, `JarvisStartupHud` → `CommanderWindow`, `AgentOrchestrator` (LLM + MCP queue), `JarvisVoiceHud`, `diagram.js` pan/zoom & `auto_close_ms`, `+15%` hover expansion, `JarvisSystemStatsHud`, Console hide/restore HUDs, general-topic auto-images & sci-fi animations, HUD-styled windows & vector icons, `ImageCardWidget` hover focus, distinct HUD silhouettes, and futuristic `NexusConsoleWindow`
