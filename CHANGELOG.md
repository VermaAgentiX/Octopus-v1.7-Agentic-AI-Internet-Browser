# VISION v1.72 — Visual Interface System for Information Orchestration Nexus

### Hover-Only Tabbed Bottom Summary Panel, Always-on-Top Bar & Browser HUD Topmost
- **Hover-Only Summary Panel & Animated Downward Collapse (`vision/ui/widgets/bottom_searchbar.py`, `vision/ui/commander_window.py`)**:
  - Restricted `BottomSearchBarWidget.output_drawer` visibility strictly to mouse hover over the bottom searchbar or summary panel (`set_hovered`, `260ms` leave debounce) and moved `error_banner` into a bounded `error_scroll` (`max-height: 92px`) outside `output_drawer`.
  - Added `QPropertyAnimation` (`b"maximumHeight"`, `190ms`, `QEasingCurve.Type.OutCubic`) so clicking **Hide** (`hide_output_drawer()` / `Window -> Hide Summary Panel`) or leaving hover collapses the summary panel smoothly downward.
  - Added `_sync_tab_size_policies()`, `_summary_content_height()`, and `_sync_open_drawer_height()` so `response_view` fits content responsively without dead vertical space across window resizes and tab switches.
- **Tabbed Intelligence HUDs & Suppressed Floating `CommandHud` (`vision/hud/base_hud.py`, `vision/hud/hud_coordinator.py`, `vision/ui/widgets/bottom_searchbar.py`)**:
  - Added `BaseHoloHud.set_embedded_mode(True)` and `HudCoordinator.set_tab_host()` to embed `AgentIntentHud`, `AgentPerformanceHud`, `LiveAgentTerminalHud`, `ContextExplorerHud`, and `AgentNeuralGraphHud` as tabs (`Intent`, `Agent Performance`, `Terminal`, `Context`, `Neural Graph`) inside the searchbar summary panel.
  - Moved `tool_list` out of `Summary` into a dedicated **Tools** tab (`_tools_tab`) while `EventBus` continues driving `AgentActivityHud`.
  - Suppressed floating `CommandHud` windows when `CommanderWindow` is attached, routing `Summary` text, streams, and errors directly into the searchbar panel.
- **Always-on-Top Searchbar & Hover-Topmost Browser HUD (`vision/ui/commander_window.py`, `vision/ui/browser_window.py`, `vision/viz/viz_window.py`, `vision/core/workspace_manager.py`)**:
  - Enforced `CommanderWindow` topmost z-order via `_ensure_topmost()`, `raise_active()`, `WorkspaceManager.keep_commander_on_top()`, `WindowDeactivate` handling, and Win32 `SetWindowPos(..., HWND_TOPMOST, ..., SWP_NOACTIVATE)`.
  - Updated `BrowserWindow` (`_show_hover_controls()` / `_hide_hover_controls()` and child `eventFilter`) to elevate hovered browser instances above other windows (`_set_win32_topmost` + `raise_()`) while keeping the bottom searchbar on top.

### Empty-Space-First & Overlay Spatial HUD Placement
- **No Automatic Grid Re-Tiling (`vision/core/layout_engine.py`, `vision/core/viz_manager.py`)**:
  - Added `LayoutEngine.find_empty_area_rect()` and `LayoutEngine.compute_overlay_geometry()` in `resolve_spatial_geometry()`, and removed automatic grid re-tiling from `VisualizationManager.create_or_replace()` so existing HUDs retain their positions and new HUDs fill empty screen areas first or stagger cleanly as overlays when the screen is filled.

### Visual Query Prefix Stripping, Typo Fallback & Strict Relevance Scoring
- **Visual Decision & Image Search Fixes (`vision/visual/visual_decision.py`, `vision/visual/image_search.py`)**:
  - Added `_HUD_PREFIX_NOISE_RE` and `_extract_corrected_subject()` in `visual_decision.py` so titles like `"J.A.R.V.I.S. // who is john fabreau"` extract `"john fabreau"` (with corrected entity fallback like `"Jon Favreau"`).
  - Fixed `_score_relevance()` returning `1.0` on empty tokens (now returns `0.0`), collapsed dotted acronyms in `_extract_query_tokens()`, and scored candidates per query in `ImageSearchClient.search_images()`.

### Repository Cleanup
- Removed unused legacy v1.0 Qt Designer modules (`designer.py`, `notes.py`, `about.py`, `window4.py`, `researcher.py`, `resource_rc.py`, `UML/`), pre-rebrand leftovers (`Octopus v1.71.rar`, `octopus_state.db`), and unrelated scratch scripts/assets (`af3c183`).

### Visual Search Depth, Source-Aware Image Extraction & Settings Sync
- **Increased Visual Cap (`vision/core/models.py`, `vision/visual/visual_decision.py`, `vision/ui/console_pages/settings_page.py`)**: Raised `VisualSettings.max_images` and `VisualContext.max_images` defaults from `3` to `7` (range `1–10`), updated `HudSettingsPage` slider bounds to `1–10`, and removed the `min(2, max_images)` cap on `person` and `diagram` categories.
- **Cleaner Visual Query Extraction (`vision/visual/visual_decision.py`, `vision/core/viz_manager.py`, `vision/visual/image_search.py`, `vision/visual/widgets/image_preview.py`)**: Added `_HUD_SUFFIX_NOISE_RE` and `//` subheader stripping in `_clean_query_phrase()`, and propagated `entities` (`facts` + `tags`) and `page_urls` (`sources`) from `VisualizationManager` into `VisualEngine.process_request(...)` for page-aware image retrieval and preview rendering (`tests/test_visual_integration.py`, full suite: **90 passed**).

### Platform Rebrand (`VISION`) & Repository Rename
- Renamed the project, Python package (`vision/`), MCP server/proxy (`vision_mcp_stdio.py`, `get_vision_status`, `ask_vision_agent`, `vision://presentation-capabilities`), environment variables (`VISION_*`), JS bridge/namespace (`VisionViz`, `visionBridge`, `VisionKnowledgeGraphEngine`), UI titles/branding, and GitHub repository (`VermaAgentiX/VISION-Visual-Interface-System-For-AI-Agents`) to **VISION** (**Visual Interface System for Information Orchestration Nexus**).

### Antigravity CLI Integration (`agy`) in Bottom Search Bar
- **Modular Antigravity Provider Package (`vision/providers/antigravity/`)**:
  - `cli_manager.py` (`AntigravityCliManager`, `CliResult`): Automatic `agy` CLI detection across `PATH` and standard Windows install paths; safe `list[str]` subprocess execution without `shell=True`, separated `stdout`/`stderr`, and `CREATE_NO_WINDOW`.
  - `auth_manager.py` (`AntigravityAuthManager`, `AntigravityAuthStatus`, `parse_login_status_output`): Non-blocking status check (`agy login --status`), browser OAuth flow (`agy login`) only when unauthenticated, account email display, and disconnect (`agy logout`) without storing credentials or bypassing OAuth.
  - `model_manager.py` (`AntigravityModelManager`, `parse_models_output`, `resolve_model_selection`, `is_valid_model_id`): Dynamic model discovery via `agy models` with validated CLI IDs stored in `itemData`, automatic medium-tier default (`gemini-helium-medium`), and graceful fallback when CLI or saved models are unavailable.
  - `streaming.py` (`parse_ndjson_line`, `is_permission_error_text`, `format_permission_guidance`): Parses verified `agy --output-format stream-json` NDJSON events (`init`, `step_update`, `result`), strictly distinguishing structured `tool` execution/error events from assistant text and surfacing actionable permission guidance without `--dangerously-skip-permissions`.
  - `agent_controller.py` (`AntigravityAgentController`): Non-blocking streaming execution off the Qt GUI thread, live state machine (`Ready`, `Thinking`, `Executing Tools`, `Completed`, `Failed`, `Cancelled`), session continuity via `--conversation <id>` (with stale-ID recovery), cancellation (`terminate`/`kill`), and detection of direct VISION visualization MCP tool calls.
- **Bottom Search Bar & Settings Integration (`vision/ui/widgets/bottom_searchbar.py`, `vision/ui/widgets/antigravity_settings.py`, `vision/ui/commander_window.py`, `vision/ui/console_pages/settings_page.py`, `vision/ui/nexus_console.py`)**:
  - Added provider selector, dynamic Antigravity model `QComboBox`, auth status (`Antigravity ● Connected` + account identity), `Connect Antigravity` / `Disconnect` / `Refresh` / `New Chat` actions, execution status pill, cancel button, duplicate-submit guard, distinct tool-activity list, error banner, and collapsible/expandable streaming response drawer directly in `CommanderWindow`.
  - Added `AntigravitySettingsWidget` to the Console `Agent & Information Modes` settings tab with live auth/model/timeout/session sync.
- **Orchestrator & Persistence (`vision/core/models.py`, `vision/core/agent_orchestrator.py`, `vision/core/workspace_manager.py`, `vision/app.py`)**:
  - Extended `AgentSettings` with `antigravity_model`, `antigravity_conversation_id`, and `antigravity_timeout_sec`; routed `provider="antigravity"` through `AntigravityAgentController`, preserving VISION MCP tool access and skipping redundant `auto_project_hud` overlays when `agy` already projects HUDs via MCP.
  - Added `tests/test_antigravity_cli_integration.py` (7 tests; verified **18 passed in 20.95s** across `test_antigravity_cli_integration.py`, `test_console_redesign.py`, and `test_overhaul_performance_and_huds.py`, plus live `agy` CLI auth/model/streaming verification).

### Source-Aware AI Visual Intelligence & First-Class Browser HUD
- **Unified Source Attribution Schemas (`vision/core/models.py`, `vision/presentation/data_validator.py`, `vision/presentation/information_engine.py`)**:
  - Enriched `SourceLink` with `source`, `snippet`, `credibility`, `verified`, `retrieved_at`, `claim_ref`, and alias coercion; added optional item-level `source_url` / `source_name` to `InfoSection`, `FactItem`, `ResearchFindingItem`, `TimelineEvent`, `GraphNode`, and `ComparisonEntity`; and added `sources: list[SourceLink]` across all relevant HUD payloads (`validate_viz_payload` normalizes and deduplicates `sources` across all supported `VizType`s).
- **Source-Click Routing into Multi-Search Browser HUD (`vision/core/viz_manager.py`, `vision/core/workspace_manager.py`, `vision/ui/browser_window.py`, `vision/viz/viz_window.py`)**:
  - Added `VisualizationManager.open_source_in_browser(...)` and `WorkspaceManager.open_source_url(...)` / `dispatch_active_source_url(...)` so clicking any source reference in WebEngine or native HUDs opens the exact URL inside VISION's existing unfrozen Multi-Search `BrowserWindow` instance (or creates and reuses a floating `multisearch-browser` HUD if none exists).
  - Updated `_VizWebPage` (`acceptNavigationRequest` and `createWindow`) and `_CleanWebPage` (`_RedirectPopupPage`) so external links and `target="_blank"` links stay inside VISION's Browser HUD instead of opening an external OS browser.
  - Separated `BrowserWindow._is_frozen` from `always_on_top_default`, added `url_navigated` / `title_synced` signals, `set_source_context()`, `go_back()`, `go_forward()`, `reload_page()`, `extract_page_snapshot()`, and `get_snapshot()`, and added `set_density_state` / `set_peer_rects_provider` / `apply_filter` / `run_graph_action` to `VisualizationWindow`.
- **Clickable Sources Across WebEngine & Native HUDs (`vision/assets/web/renderers/`, `vision/assets/web/styles/hud.css`, `vision/hud/`, `vision/components/source_card.py`, `vision/visual/widgets/source_attribution.py`)**:
  - Added `VisionViz.openSourceUrl`, `VisionViz.renderSourcesBar`, delegated `http`/`https`/`[data-source-url]` click interception, and automatic `#hud-auto-sources` footer attachment in `core.js`; upgraded `information.js`, `research.js`, `knowledge_graph.js`, `timeline.js`, `document_viewer.js`, `comparison.js`, `chart.js`, `diagram.js`, and `image_gallery.js`.
  - Added `BaseHoloHud.source_clicked` + `set_sources(...)` chip bar, disabled external OS link opening on `QTextBrowser` in `CommandHud`, `ResearchHud`, and `NavigationHud`, and wired `HudCoordinator`, `SourceCardWidget`, and `SourceAttributionWidget` to `open_source_in_browser`.
- **First-Class FastMCP Browser HUD Control & Evidence Pipelines (`vision/mcp_server/tools.py`, `vision/app.py`, `vision/core/agent_orchestrator.py`, `vision/core/contextual_knowledge.py`, `vision/ui/console_pages/mcp_page.py`)**:
  - Added 4 FastMCP tools (**91 tools total**): `open_source_in_browser`, `control_browser_hud`, `launch_multi_search`, and `get_browser_state` (with bridge handlers `browser.open_source`, `browser.control`, `browser.multi_search`, `browser.state`).
  - Propagated retrieved `sources` through `AgentOrchestrator` and `ContextualKnowledgeEngine` into all generated HUD panels and expanded dimensions.
- **Tests (`tests/test_source_aware_browser_hud.py`)**: Added 6 end-to-end tests covering source schema propagation, WebEngine/Native source click routing into `BrowserWindow`, JS/CSS hooks, FastMCP browser HUD control & multi-search, and orchestrator/knowledge source propagation (full suite: **73 passed in 62.27s**).

### Console Dashboard & Control Center Redesign
- **Design System & Component Library (`vision/ui/theme.py`, `vision/ui/icons.py`, `vision/ui/console_components.py`)**:
  - Updated `ThemeSpec` and `build_nexus_stylesheet()` with unified dark surface hierarchy (`bg_root`, `bg_panel`, `bg_card`, `bg_elevated`, `bg_input`), clean UI sans-serif typography (`Segoe UI` / `Inter`) with monospace reserved for telemetry/logs/IDs, and expanded vector HUD icons in `icons.py`.
  - Built reusable components: `WorkspaceHeader`, `SectionHeader`, `MetricCard`, `StatusIndicator`, `SearchField`, `FilterBar`, `EmptyStateWidget`, `SettingsSection`, `ConnectionCard`, `ProgressIndicator`, `LoadingState`, `ErrorState`, `SplitPane`, `ConfirmationDialog`, and `ActivityFeed`.
- **Unified Application Shell & Command Palette (`vision/ui/console_shell.py`, `vision/ui/command_palette.py`, `vision/ui/nexus_console.py`)**:
  - Built `NavigationSidebar` (grouped under **WORKSPACE**, **INTELLIGENCE**, and **SYSTEM**, collapsible, live active-HUD badge, persisted collapse state), `GlobalCommandBar` (page context, command input, `Ctrl+K` palette trigger, agent/MCP/voice pills, activity drawer toggle, clock, settings button), and `ActivityDrawer` (resizable right splitter drawer, collapsed by default, category + search filtering, persisted open state & width).
  - Added keyboard-driven `Ctrl+K` `CommandPaletteDialog` with command filtering and direct `"Ask J.A.R.V.I.S."` query fallback.
- **Redesigned All 8 Workspace Pages (`vision/ui/console_pages/`)**:
  - `overview_page.py`: Compact 6-metric status strip, Command Center with compact `HoloConsoleCoreWidget`, voice/multi-search/cancel/follow-up controls, quick prompts, live Active Operations, Quick Actions, and Recent Activity.
  - `visualizations_page.py`: Clear empty state, search & `VizType` filtering, multi-select bulk pin/unpin/close (preserving checks across refreshes), valid-state-gated contextual controls, `Inspector & Preview`, and `Docked Canvas` (`QMdiArea`).
  - `multisearch_page.py`: Query execution bar, built-in engines, Custom Workspace Builder with `{query}` guidance and browser capture, plus Saved Workspace cards (`Open`, `Edit`, confirmed `Delete`).
  - `research_page.py` + `vision/core/storage.py`: 5-tab library (`Recent Searches`, `Research Sessions`, `Bookmarks`, `Saved Results`, `Exported Reports`) with date/mode/text filters, sorting, per-item deletion (`get_search_history_records`, `delete_search_history_item`), SQLite snapshot reopening, and PDF/screenshot export.
  - `agentops_page.py`: Status cards, empty/disconnected state, nested `SplitPane` cockpit (Intent & Plan bound to `plan_steps`, Live Tool Activity, `_NeuralGraphCanvas` + pop-out, Findings & Selected Context tabs, and searchable/severity-filtered Execution Terminal).
  - `mcp_page.py`: Server/client/request/latency cards, non-blocking TCP endpoint test, secret-safe config cards, categorized catalog of all **87 FastMCP tools**, `Resources & Prompts`, and `Diagnostics`.
  - `system_monitor_page.py`: Host CPU, RAM, async GPU/VRAM/temp, Disk, process RSS MB, active sessions, and `NativeChartWidget` utilization trend chart.
  - `settings_page.py`: Organized 3-tab settings center (`Appearance & Spatial` with live preview card, `Agent & Information Modes`, `Voice & Visual Intelligence`).

### J.A.R.V.I.S. Holographic Browser HUD & Multi-Webpage Support
- **Frameless Translucent Web HUD (`vision/ui/browser_window.py`, `vision/viz/viz_window.py`)**:
  - Added `"webpage"` holographic visor silhouette in `_HoloGlassCanvas` (chamfered top-right & bottom-left mint bevels, cyan corner reticles, hover illumination, and scanline sweep).
  - Rebuilt `BrowserWindow` with `FramelessWindowHint` + `WA_TranslucentBackground`, J.A.R.V.I.S. HUD header (`●`, `[WEB HUD]`/engine badge, draggable grip, `◐` opacity cycling, `▾` collapse/expand, `◎` always-on-top + freeze pin, `⤢` maximize/restore, `×` animated close), compact navigation strip, 8-edge resize, and right-click context menu.
- **Multi-Browser Agent Projection (`vision/core/viz_manager.py`, `vision/core/layout_engine.py`, `vision/app.py`, `vision/mcp_server/tools.py`)**:
  - Added `show_webpages` MCP tool (`viz.show_webpages` bridge handler, `VisualizationManager.show_webpages`) to open and tile one or multiple J.A.R.V.I.S. Browser HUDs cleanly (`grid`, `columns`, `rows`, `focus_left`, `focus_right`, `spatial`).
  - Propagated `HudSettings` updates live to Multi-Search browsers and `webpage` HUDs.
- **Tests (`tests/test_console_redesign.py`)**: Added regression coverage for the redesigned console, responsive sizing, and J.A.R.V.I.S. Browser HUD / `show_webpages` MCP round-trip (verified `16 passed` across `test_console_redesign.py`, `test_ui_and_all_tools.py`, `test_viz_engine.py`, `test_mcp_roundtrip.py` after final edit).

---

# VISION — Contextual Intelligence & Knowledge Graph Overhaul

### Summary of Circular Scanner HUD UI & Alignment Fixes
- **Scrollbar Elimination (`vision/viz/viz_window.py`, `vision/assets/web/styles/hud.css`)**: Disabled `QWebEngineSettings.WebAttribute.ShowScrollBars` on `circular_scanner` pages and enforced `overflow: hidden !important` plus `::-webkit-scrollbar { display: none; }` on `body.circular-mode` and `.scanner-shell`.
- **Centered Alignment & Title Pill (`viz_window.py`, `circular_scanner.js`)**: Centered `_pill_wrap` symmetrically in `_top_bar` using balanced `addStretch(1)` on both sides, expanded title display to 26 characters, and upgraded the SVG canvas to `viewBox="0 0 520 520"` (`cx=260, cy=260`) with `preserveAspectRatio="xMidYMid meet"`.
- **Enhanced Information Visualization (`circular_scanner.js`)**: Added concentric radial metric progress arcs (`r=86`), dynamically sized orbital telemetry pods (`108px`–`144px` wide) supporting both `percent` and `progress` without awkward clipping, 2-line wrapped `core_subtitle` inside the core, and a bottom `.scanner-detail-bar` inspector updated on hover/click.
- **Test Update (`tests/test_startup_and_agent_searchbar.py`)**: Updated `test_system_stats_hud_top_right_and_circular_scanner_upgrade` for the `520×520` viewBox and `.scanner-detail-bar` inspector (full suite: **63 passed**).

### Summary of Contextual Knowledge & Knowledge Graph Changes
- **Contextual Knowledge Engine (`vision/core/contextual_knowledge.py`)**: Implemented `ContextualKnowledgeEngine`, `KnowledgeDomainClassifier` (19 domains), `KnowledgeCoveragePlanner`, `KnowledgeDependencyResolver`, `KnowledgePriorityScorer` (integrated with `InformationPreferenceEngine`), `KnowledgeRelationshipBuilder`, and `KnowledgeBriefingGenerator` (6-layer educational briefing, 3-level progressive disclosure, evidence verification guard, and non-redundant spatial HUD orchestration).
- **Knowledge Graph Readability & Layout Overhaul (`knowledge_graph.js`, `models.py`, `contextual_knowledge.py`, `tools.py`, `app.py`, `viz_window.py`)**:
  - Enriched `GraphNode`, `GraphEdge`, and `KnowledgeGraphPayload` with semantic `cluster_id`, `parent_id`, `importance`, `level`, `relation_type`, `density_mode`, and `auto`/`hierarchical`/`radial`/`clustered` layouts.
  - Replaced unmeasured dot-with-outside-label rendering with measured wrapped node cards, semantic cluster coloring, 3-level progressive disclosure (`1-15` / `16-40` / `41-100` / `100+` adaptive density), bundled cross-cluster edges, distinct relation-type edge styles, full-graph search, neighborhood isolation, debounced `ResizeObserver`, and a deterministic AABB bounding-box collision solver (`VisionKnowledgeGraphEngine.resolveLabelCollisions`).
- **Learning Intent & FastMCP Integration (`intent_router.py`, `tools.py`, `app.py`, `agent_orchestrator.py`)**: Added `learning_intent`, `needs_knowledge_briefing`, `subject`, and 11 FastMCP tools (`plan_contextual_knowledge`, `get_knowledge_briefing`, `expand_knowledge_dimension`, `explore_related_concept`, `get_knowledge_coverage`, `expand_knowledge_cluster`, `collapse_knowledge_cluster`, `focus_knowledge_node`, `search_knowledge_nodes`, `filter_knowledge_graph`, `get_knowledge_graph_state`).
- **Interactive Progressive HUDs (`information.js`, `knowledge_graph.js`, `viz_manager.py`)**: Added L1/L2/L3 depth switching, density-driven expansion, clickable dimension/next-question pills, and Cytoscape node exploration wired through `VisualizationManager._on_viz_ui_event`.

---

# VISION v1.71 — Overhaul Changelog & Performance Log

## Phase 1 Baseline Audit (Measured Before Modifications)

Environment: Windows (Intel Core i5-12500H, NVIDIA RTX 4050 6GB, 16GB DDR5 RAM), Python 3.11.0 (`.venv`), `QT_QPA_PLATFORM=offscreen` for repeatable headless profiling.
Baseline pytest suite: **36 passed in 18.14s**.

### Measured Baseline Metrics
| Metric | Baseline Value | Root Cause Identified |
|---|---:|---|
| `qt_import_ms` | 75.17 ms | Baseline PySide6 widgets import |
| `app_import_ms` | 1,644.82 ms | Eager imports of `fastmcp`/`uvicorn` (700.5 ms), `nexus_console` + `pandas` + `QWebEngineView` (417.3 ms), `agent_orchestrator` + `httpx` (282.9 ms) |
| `total_cold_init_ms` (to first visible window) | 1,772.97 ms | Synchronous import & eager construction of hidden `NexusConsoleWindow`, `CommanderWindow`, `JarvisSystemStatsHud`, `McpServerRunner` before showing first window |
| `resolve_provider()` (`auto` with no API keys) | 1,048.30 ms | Synchronous blocking `httpx.get("http://127.0.0.1:11434/api/tags", timeout=1.0)` Ollama fallback probe |
| `ask_status_ms` (stub LLM) | 3.60 ms | Emits `query_started` quickly, but waits for full response before any HUD content appears |
| `ask_finish_ms` (50ms stub LLM -> `viz.present`) | 192.92 ms | Non-streaming response + full QWebEngine HUD creation on GUI thread |
| `viz_create_ms` (single QWebEngine HUD) | 17.94 ms sync + async Chromium load | Loads all 7 vendor JS bundles (`plotly`, `mermaid`, `cytoscape`, `highlight`, `marked`, `purify`, `qwebchannel`) per window |
| `max_qt_tick_gap_ms` (during query + HUD projection) | 139.26 ms | GUI-thread WebEngine allocation & synchronous setup |
| `rss_qt_mb` -> `rss_after_imports_mb` | 33.79 MB -> 221.22 MB | +187.4 MB eager module preload at startup |
| `rss_full_ui_mb` / `rss_with_1_viz_mb` | 245.92 MB / 298.75 MB | Hidden console + eager WebEngine profile/views |
| `StateStore` connection hygiene | File lock on temp DB | `with sqlite3.connect(...)` did not close connections explicitly |

---

## Ranked Implementation Plan

1. **[P0] Core Performance Infrastructure (`core/performance_manager.py`, `core/event_bus.py`, `core/async_manager.py`) & Bottleneck Fixes**
   - Thread-safe `EventBus`, `AsyncManager` (persistent `httpx.Client` connection pool + reusable `QThreadPool` workers), `PerformanceManager` (FUI, latency, memory, CPU/GPU tracking).
   - Fix `StateStore` connection closing + SQLite WAL mode + non-blocking history writes.
   - Defer heavy imports (`fastmcp`, `pandas`, `QWebEngineWidgets`, `NexusConsoleWindow`, `McpServerRunner`) in `vision/app.py` and `nexus_console.py` so first visible window renders fast.
   - Remove blocking Ollama auto-probe fallback in `AgentOrchestrator.resolve_provider()` (respect explicit `provider="ollama"` while adhering to Rule 5).
   - Debounce `CommanderWindow` resize/hover opacity updates; reduce `JarvisSystemStatsHud` idle repaint/GPU-poll overhead; conditionally load vendor JS in `viz_shell.html`.
2. **[P0] Smart Context Management (`core/context_manager.py`) & Intent Routing (`core/intent_router.py`)**
   - Session-isolated conversation memory, sliding-window compaction, compact workspace summary cache, deduplication, and payload/token measurement.
   - Sub-5ms deterministic `IntentRouter` classifying task category, execution mode, and recommended HUD types.
3. **[P0] Progressive Streaming & Parallel Retrieval (`core/agent_orchestrator.py`, `core/search_service.py`)**
   - Immediate FUI delivery: instant request card + intent + mode -> progressive status/tool events -> partial text streaming (Gemini SSE, OpenAI SSE, optional Antigravity SDK `agent.chat()` streaming) -> parallel web & image search with caching/deduplication -> incremental HUD updates -> final response.
   - Task cancellation, retry, continue, and sensitive action confirmation hooks.
4. **[P1] Reusable Animation Manager & Native PySide6 Components (`animations/`, `components/`)**
   - Unified `AnimationManager` (fade, expand, collapse, shimmer, waveform, card reveal) respecting `low_gpu_mode` and `offscreen` tests.
   - Native GPU-light components: `MetricCard`, `ChartWidget` (QPainter bar/line/pie/radar), `SourceCard`, `ActivityTimeline`, `CodePanel`, `ArchitectureView`, `DiffPanel`, `NavigationPanel`.
5. **[P1] Information Presentation Engine, Multi-HUD Router & 9 Specialized HUDs (`presentation/`, `hud/`)**
   - `DataValidator`, `VisualizationRegistry`, `InformationPresentationEngine`, `HUDPresentationRouter`.
   - `BaseHoloHud` + 9 specialized HUDs (`CommandHud`, `ResearchHud`, `AnalyticsHud`, `TechnicalHud`, `MonitoringHud`, `ImageHud`, `AgentActivityHud`, `NavigationHud`, `VoiceHud`) with real interactive controls (expand/collapse, copy, open source, pin, retry, stop, continue, follow-up, switch HUD type, search within results, voice/visual toggles, tool details, file diffs, approval gate).
6. **[P1] System Monitor, Performance Profiler HUD & Voice Synchronization (`monitoring/`, `voice/`)**
   - Real Windows APIs (`GetSystemTimes`, `GlobalMemoryStatusEx`, `nvidia-smi`/DXGI/disk/network counters) with adaptive low-overhead polling.
   - Optional Developer Performance HUD (`Ctrl+Shift+P` / Console button) displaying live latency & resource telemetry.
   - Synchronized `VoiceController` state machine (`IDLE`, `LISTENING`, `PROCESSING`, `AGENT_ACTIVE`, `TOOL_EXECUTION`, `RESULT_AVAILABLE`, `SPEAKING`, `ERROR`), interruptible and prioritizing final summaries.
7. **[P2] Validation, 15-Scenario Test Suite & Before/After Benchmarks**
   - Comprehensive automated tests covering all 15 representative workflows, non-blocking GUI checks, cancellation, error recovery, voice sync, and memory/thread cleanup.

---

## Before vs. After Performance Benchmarks (Measured)

| Metric | Baseline (Before) | Overhaul (After) | Improvement |
|---|---:|---:|---:|
| `app_import_ms` | 1,644.82 ms | 349.03 ms | **4.7x faster** |
| Cold startup to first visible window | 1,772.97 ms | 464.55 ms | **3.8x faster** |
| RSS after app imports | 221.22 MB | 71.98 MB | **-67.5% RAM** |
| RSS with active HUD (Native vs WebEngine) | 298.75 MB | 99.87 MB | **-66.6% RAM** |
| `resolve_provider()` (`auto`, no keys) | 1,048.30 ms | 0.01 ms | **Eliminated blocking probe** |
| Submission feedback latency | — | 0.02 ms | **< 50 ms target met** |
| Intent + initial status latency | 3.60 ms | 0.12 ms / 0.14 ms | **25x faster** |
| First Useful Information (50 ms stub LLM) | 192.92 ms | 54.81 ms | **3.5x faster (~4.8 ms overhead)** |
| Max Qt frame tick gap during query/HUD | 139.26 ms | 17.89 ms | **7.8x smoother (~60 FPS)** |
| Pytest suite (`tests/`) | 36 passed (18.14 s) | 43 passed (14.79 s) | **+7 new overhaul test suites** |

---

## Modifications Log
- **Core Infrastructure (`vision/core/`)**:
  - Added `event_bus.py`: thread-safe cross-thread `EventBus` using Qt `QueuedConnection` for progressive streaming events.
  - Added `async_manager.py`: bounded reusable `QThreadPool` + persistent connection-pooled `httpx.Client` (`AsyncManager`).
  - Added `performance_manager.py`: tracks startup milestones, per-query submission/intent/FUI/render/completion latencies, cache hits, and RSS memory (`PerformanceManager`).
  - Added `intent_router.py`: sub-millisecond deterministic `IntentRouter` classifying task category, execution mode, entities, and recommended HUD categories.
  - Added `context_manager.py`: session-isolated `ContextManager` with sliding-window compaction, deduplication, cached project metadata summary, and token estimation.
  - Added `search_service.py`: parallel DuckDuckGo + Wikipedia `SearchService` with TTL cache and in-flight deduplication.
  - Upgraded `agent_orchestrator.py`: added progressive streaming (Gemini SSE, OpenAI SSE, optional Google Antigravity SDK with observable tool hooks preserving existing auth), parallel web search, local system-monitoring fast path, request cancellation/retry/continue, and removed automatic Ollama probe fallback from `auto` mode.
  - Fixed `storage.py`: ensured `sqlite3` connections always close cleanly via `contextlib.closing` + enabled SQLite WAL mode.
  - Updated `models.py` (`antigravity` provider option) and `workspace_manager.py` (lazy `ensure_console_window()` + subsystem references).
- **Bootstrap & MCP (`vision/app.py`, `vision/mcp_server/server.py`, `vision/bridge/qt_bridge.py`)**:
  - Deferred heavy imports (`fastmcp`, `uvicorn`, `pandas`, `QWebEngineWidgets`, `NexusConsoleWindow`) using PEP 562 lazy module exports and on-demand `NexusConsoleWindow` instantiation.
  - Displayed `JarvisStartupHud` before loading background servers; added non-blocking `McpServerRunner.start(wait=False)` option; added log ring buffer on `GuiCommandBridge` for lazy Console replay.
- **Presentation, Components & 9 Specialized HUDs (`vision/presentation/`, `vision/components/`, `vision/hud/`, `vision/animations/`, `vision/monitoring/`)**:
  - Added `DataValidator`, `VisualizationRegistry`, `InformationPresentationEngine`, and `HUDPresentationRouter`.
  - Added `AnimationManager` honoring `animations_enabled`, `low_gpu_mode`, and `offscreen` tests.
  - Added native PySide6 components: `MetricCardWidget`, `NativeChartWidget` (`QPainter` bar/line/pie/area), `SourceCardWidget`, `ActivityTimelineWidget`, `CodePanelWidget` (`QSyntaxHighlighter`), `ArchitectureViewWidget`, and `DiffPanelWidget` (with Approve/Reject gate).
  - Added `BaseHoloHud` + 9 specialized HUDs (`CommandHud`, `ResearchHud`, `AnalyticsHud`, `TechnicalHud`, `MonitoringHud`, `ImageHud`, `AgentActivityHud`, `NavigationHud`, `VoiceHud`) and `HudCoordinator` with live interactive controls (expand/collapse, pin, copy, retry, stop, continue, follow-up, switch HUD, filter results, toggle voice/visuals).
  - Added `SystemMonitor` and `PerformanceProfilerHud`.
- **Voice, Visual & Existing UI Polish (`vision/voice/`, `vision/visual/`, `vision/ui/`, `vision/assets/web/`)**:
  - Added `VoiceAppState` state machine + `EventBus` synchronization to `VoiceController`.
  - Updated `ImageSearchClient` and `ImageLoader` to reuse pooled `httpx.Client` and search image sources concurrently.
  - Debounced `CommanderWindow` resize/hover opacity updates and added Profiler HUD / Cancel actions.
  - Reduced `JarvisSystemStatsHud` idle repaint rate and GPU subprocess polling frequency; paused timer when hidden or in `low_gpu_mode`.
  - Made `viz_shell.html` load only the vendor JS bundles required per `viz_type`; deferred `pandas` import and removed GUI-thread `time.sleep` in `nexus_console.py`.
- **Tests (`tests/test_overhaul_performance_and_huds.py`)**:
  - Added automated coverage for intent/HUD routing, schema/chart validation, session-isolated context compaction, search deduplication, streaming/cancellation/no-Ollama-fallback, all 9 specialized HUDs + profiler, and voice state synchronization.

---

## Real-Time Agent Intelligence, Intent & Context Visualization System

- **Real-Time Agent Intelligence Engine (`vision/core/agent_intelligence.py`)**:
  - Added `AgentEventEnvelope`, `AgentIntentRecord`, `ExecutionPlanStep`, `ContextItemRecord`, `ToolActivityRecord`, `AgentFindingRecord`, `TerminalLogEntry`, and `AgentTaskState` Pydantic v2 models.
  - Added `AgentIntelligenceEngine` providing task/session isolation, duplicate `event_id` protection, out-of-order/late sequence handling, automatic secret redaction, in-place tool call correlation by `call_id`, evidence-enforced finding verification states (`VERIFIED`, `PRELIMINARY`, `UNVERIFIED`, `DISPUTED`, `FAILED_TO_VERIFY`), real execution terminal logs, and directional neural orchestration graph construction.
- **FastMCP Activity Reporting & Inspection Tools (`vision/mcp_server/tools.py`, `vision/app.py`)**:
  - Added 12 MCP tools: `publish_agent_intent`, `publish_execution_plan`, `publish_context_selected`, `publish_context_updated`, `publish_tool_activity`, `publish_agent_finding`, `publish_agent_progress`, `publish_agent_error`, `publish_agent_completion`, `get_agent_activity_state`, `get_agent_context_state`, `get_agent_execution_plan`.
  - Updated `AUTONOMOUS_AGENT_INSTRUCTIONS` to report real intent, plans, context, tool runs, and evidence-backed findings without fabricating progress or exposing private reasoning.
- **Specialized Intelligence HUDs & AgentOps Console (`vision/hud/`, `vision/ui/nexus_console.py`)**:
  - Added `AgentIntentHud`, `ExecutionPlanHud`, `ContextExplorerHud`, `AgentNeuralGraphHud` (interactive pan/zoom/node-inspect/animated active nodes), `LiveAgentTerminalHud`, and `AgentPerformanceHud`.
  - Added `07 AgentOps Live` 3-column cockpit and `06F // INFORMATION PREFERENCES & MODES` (`Focus`, `Balanced`, `Developer` + 15 persisted toggles) to `NexusConsoleWindow`.
- **Information Preference & Smart Routing (`vision/presentation/preference_engine.py`, `vision/presentation/hud_router.py`, `vision/hud/hud_coordinator.py`)**:
  - Added `InformationPreferenceEngine` classifying information items as `ESSENTIAL`, `RELEVANT`, or `OPTIONAL` with explicit user-request priority overrides.
  - Integrated `AgentIntelligenceEngine` + `InformationPreferenceEngine` into `HUDPresentationRouter` and `HudCoordinator`.
- **UI & HUD Interaction Upgrades (`vision/ui/system_stats_hud.py`, `vision/viz/viz_window.py`, `vision/hud/base_hud.py`)**:
  - Relocated `JarvisSystemStatsHud` to top-right with interactive CPU/RAM/GPU/DSK orbital pods, rim micro-controls, and context menu.
  - Added 8-edge/corner resize, maximize/restore, opacity scroll/cycle, copy content, and JS `ui_event` handling across WebEngine and native HUDs.

