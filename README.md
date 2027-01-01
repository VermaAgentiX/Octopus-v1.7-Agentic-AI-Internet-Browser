# VISION — Visual Interface System for Information Orchestration Nexus

> **Model-Independent Spatial Holographic HUD & Multi-Search Desktop Environment powered by FastMCP, Qt WebEngine.**

**VISION** (*Visual Interface System for Information Orchestration Nexus*) transforms external AI agents (Google Antigravity / Gemini, Claude, OpenAI, Ollama, or any MCP-compatible client) into a **J.A.R.V.I.S.-style spatial visual intelligence experience**. The AI agent handles reasoning, research, and autonomous presentation planning—VISION projects transparent, interactive holographic overlays directly onto your desktop while preserving its classic parallel multi-search browser, notes maker, voice input, and research history tools.

---

## Visual Showcase

### 1. Multi-Perspective Spatial Arc Reactor (9 Simultaneous HUDs)
Autonomous 9-panel spatial presentation combining two live 60 FPS animations (10-coil Arc Reactor core + Harmonic Flux Oscilloscope), a frameless circular telemetry scanner, Mark III vs. Mark VI comparison matrix, Stark energy knowledge graph, conversion flowchart, evolution timeline, and output bar chart.

![9-HUD Spatial Arc Reactor](docs/screenshots/jarvis_arc_reactor_9hud.png)

### 2. Real-Time AI News Spatial Briefing (Transparent Desktop Overlay)
Frameless translucent HUDs floating directly over the desktop with a central rotating **AI Pulse** circular scanner, verified research synthesis, frontier model brief, and horizontal pulse timeline.

![AI News Spatial HUD](docs/screenshots/jarvis_ai_news_spatial.png)

### 3. Interactive Physics Simulation — DC Motor
Live electromagnetic simulation with adjustable voltage slider, polarity reversal, pulse/pause controls, synchronized theory HUD, and Plotly torque-speed characteristic curves.

![DC Motor Live Simulation](docs/screenshots/jarvis_dc_motor_sim.png)

### 4. Brand & Ecosystem Intelligence — Verma AgentiX
7-HUD spatial briefing featuring an animated SAM2/GroundingDINO local CV pipeline, edition comparison matrix, ecosystem knowledge graph, and workflow architecture.

![Verma AgentiX 7-HUD Briefing](docs/screenshots/jarvis_vermaagentix.png)

### 5. Spatial Character Dossier Over Active IDE
True translucent overlays (`rgba(3, 20, 30, 0.38)`) allowing underlying workspace tools and code editors to remain visible through the HUDs.

![Doctor Doom Spatial Overlay](docs/screenshots/jarvis_doctor_doom.png)

---

## Core Capabilities

### Autonomous Spatial Holographic HUDs
- **Chromeless Translucent Overlays**: Built with `Qt.FramelessWindowHint`, `Qt.WA_TranslucentBackground`, transparent `QWebEnginePage`, delicate cyan/turquoise/amber corner brackets, **5-stage mechanical hover expansion** (`COMPACT → EXPANDED → MAXIMIZED`) with spatial collision avoidance, `280ms` exit-delay, and interaction locking.
- **Developer Mode by Default**: Exposes structured agent intent, execution plans, selected context, tool activity, verified findings, sources, performance metrics, and errors/recovery (while never exposing private chain-of-thought), with Focus and Balanced modes preserved in SQLite.
- **Optional Click-Through Mode**: Toggle `WindowTransparentForInput` per projection so ambient overlays let clicks pass straight to underlying desktop apps.
- **Spatial Layout Engine**: Positions projections across 9 non-overlapping peripheral and central zones (`center`, `top_center`, `top_left`, `top_right`, `left`, `right`, `bottom_left`, `bottom`, `bottom_right`), searches remaining empty screen areas without rearranging existing HUDs into a grid, and layers new HUDs cleanly in a staggered overlay when the screen is filled.
- **33 Visualization Types** (`ALL_VIZ_TYPES`):
  - **Core (13)**: `circular_scanner`, `information`, `comparison`, `chart`, `knowledge_graph`, `diagram`, `timeline`, `research`, `dashboard`, `code`, `image_gallery`, `webpage`, `custom_hud`
  - **Agent Intelligence (7)**: `agent_intent`, `execution_plan`, `agent_activity`, `context_explorer`, `agent_neural_graph`, `terminal`, `agent_performance`
  - **Developer & Engineering (7)**: `api_explorer`, `database_explorer`, `file_explorer`, `code_diff`, `debugger`, `architecture_map`, `network_monitor`
  - **Data & Information (6)**: `data_table`, `geospatial_map`, `workflow_simulator`, `document_viewer`, `media_inspector`, `decision_matrix`

### Control Console, Bottom Search Bar & Classic Multi-Search Preserved
- **Native Antigravity CLI (`agy`) & Tabbed Hover Summary Panel in Bottom Search Bar (`CommanderWindow`)**: Always-on-top floating bottom searchbar supporting provider/model selection (`agy models`), browser OAuth (`agy login` / `agy logout`), conversation continuity (`--conversation`), cancellation, and a hover-only tabbed summary panel (`Summary`, `Intent`, `Agent Performance`, `Terminal`, `Context`, `Neural Graph`, `Tools`) with responsive content sizing and smooth animated downward collapse on `Hide` or hover exit.
- **Hover-Topmost Browser HUD**: Hovering anywhere over a `BrowserWindow` instance elevates it cleanly above other windows while keeping the bottom searchbar on top.
- **Main Control Console (`NexusConsoleWindow`)**: Unified **Neural Command Center** shell with collapsible grouped sidebar (`Overview`, `Visualizations`, `Multi-Search`, `Research & History`, `AgentOps`, `MCP Connections`, `System Monitor`, `HUD & Settings`), `Ctrl+K` Command Palette, on-demand resizable Activity Drawer, multi-select HUD Manager, Multi-Search Workspace Builder, 5-tab Research Library, 93-tool MCP Connection Center, live System Monitor, and 3-tab HUD/Voice/Visual Settings (including Antigravity CLI settings & 1–10 image cap).
- **Source-Aware HUDs & First-Class Browser HUD**: Every relevant information HUD displays clickable source references (`sources` / item-level `source_url`) that open the exact URL directly inside VISION's Multi-Search Browser HUD (`BrowserWindow`), while external FastMCP agents can also control, search, tile, and inspect Browser HUDs autonomously (`show_webpage`, `show_webpages`, `control_browser_hud`, `launch_multi_search`, `get_browser_state`, `open_source_in_browser`).
- **Classic VISION Workflows**: Parallel multi-engine search (`DuckDuckGo`, `Wikipedia`, `YouTube`, `Bing`, `Google`, `Google Images`, `ChatGPT Web`) rendered inside frameless translucent J.A.R.V.I.S. Browser HUDs, floating Commander HUD (`--hud`), legacy Intro UI (`--legacy`), voice search, rich-text drag-and-drop Notes Maker, screenshot capture, and PDF export.

---

## System Architecture

```mermaid
flowchart LR
  Agent[External AI Agent\nAntigravity / Gemini / Claude / Ollama] -->|Streamable HTTP :8765/mcp\nor Stdio Proxy| MCP[FastMCP Server\nvision/mcp_server/tools.py]
  MCP -->|Async Dispatch| Bridge[GuiCommandBridge\nQt QueuedConnection + Future]
  Bridge -->|Main Qt Thread| VM[VisualizationManager\nvision/core/viz_manager.py]
  VM --> Layout[Spatial LayoutEngine\nvision/core/layout_engine.py]
  VM --> Store[(SQLite StateStore\nvision_state.db)]
  VM --> HUD[Frameless Translucent HUDs\nQWebEngineView + QWebChannel]
  HUD -->|Local HTTP :8766| Assets[LocalWebAssetServer\nHTML / CSS / JS Renderers]
```

### Thread Safety & Performance
- **Strict GUI Thread Isolation**: FastMCP runs in a dedicated background daemon thread (`McpServerRunner`) with pre-built ASGI app, optional `VISION_MCP_TOKEN` Bearer auth (`401`), `8 MB` body cap (`413`), and multi-agent session tracking (`AgentSessionRegistry`). Every tool call crosses to the Qt main thread via `GuiCommandBridge` (`Qt.ConnectionType.QueuedConnection` + `concurrent.futures.Future` with same-thread fast-path & per-action metrics).
- **Persistent Pooled Stdio Proxy**: `vision_mcp_stdio.py` reuses pooled `McpConnectionManager` HTTP sessions with concurrency leasing and automatic disconnect recovery.
- **Shared WebEngine Profiles, Asset Caching & Incremental Rendering**: `VisualizationWindow` and `BrowserWindow` each share an in-memory-cached `QWebEngineProfile` (`MemoryHttpCache`), static `/vendor/` assets are served immutably, `payload_diff.py` skips redundant updates, and JS renderers (`core.js`, `chart.js`, `dashboard.js`, `diagram.js`, `information.js`) preserve scroll/zoom/filter state across incremental updates.

---

## FastMCP Tool Reference (93 Tools)

| Category | Tools | Purpose |
|---|---|---|
| **Autonomous Orchestrator** | `present_visualization`, `get_presentation_capabilities` | Single- or multi-panel spatial presentation across 33 `VizType`s and runtime capability discovery |
| **Core HUD & Browser Projections (18)** | `show_information`, `show_circular_scanner`, `show_comparison`, `show_dashboard`, `show_chart`, `show_knowledge_graph`, `show_diagram`, `show_timeline`, `show_research`, `show_code`, `show_image_gallery`, `show_webpage`, `show_webpages`, `open_source_in_browser`, `control_browser_hud`, `launch_multi_search`, `get_browser_state`, `show_custom_hud` | Create/replace core holographic HUDs and autonomously navigate, search, tile, and inspect floating Multi-Search Browser HUDs |
| **Agent Intelligence HUDs (7)** | `show_agent_intent`, `show_execution_plan`, `show_agent_activity`, `show_context_explorer`, `show_agent_neural_graph`, `show_terminal`, `show_agent_performance` | Project agent intent, plans, context, live tool activity, graphs, logs, and performance |
| **Developer & Data HUDs (13)** | `show_api_explorer`, `show_database_explorer`, `show_file_explorer`, `show_code_diff`, `show_debugger`, `show_architecture_map`, `show_network_monitor`, `show_data_table`, `show_geospatial_map`, `show_workflow_simulator`, `show_document_viewer`, `show_media_inspector`, `show_decision_matrix` | Engineering inspectors, diffs, debuggers, tables, maps, workflows, documents, media, and weighted decision matrices |
| **Lifecycle, Density, Batch & Filter (13)** | `batch_visualization_ops`, `update_visualization`, `update_visualization_section`, `expand_visualization`, `collapse_visualization`, `pin_visualization`, `switch_visualization_type`, `filter_visualization`, `close_visualization`, `close_all_visualizations`, `list_visualizations`, `get_visualization_status`, `arrange_workspace` | Single-round-trip batching, adaptive density (`compact`/`expanded`/`maximized`), in-place type switching, section updates, filtering, and spatial arrangement |
| **AgentOps Telemetry (12)** | `publish_agent_intent`, `publish_execution_plan`, `publish_context_selected`, `publish_context_updated`, `publish_tool_activity`, `publish_agent_finding`, `publish_agent_progress`, `publish_agent_error`, `publish_agent_completion`, `get_agent_activity_state`, `get_agent_context_state`, `get_agent_execution_plan` | Real-time structured agent execution reporting & inspection |
| **Telemetry, Voice, Visual & Queue (17)** | `get_application_status`, `get_vision_status`, `get_active_windows`, `get_agent_connection_status`, `get_system_information`, `notify_user`, `report_task_start`, `report_task_progress`, `announce_task_summary`, `speak_update`, `stop_voice`, `get_voice_status`, `evaluate_visual_context`, `get_visual_status`, `get_pending_user_requests`, `ask_vision_agent` | Platform telemetry, alerts, bilingual J.A.R.V.I.S. voice sync, contextual visuals, and searchbar queue |

FastMCP also exposes:
- **Resource**: `vision://presentation-capabilities`
- **Prompt**: `autonomous_presentation_guide`

---

## Quick Start

### 1. Create Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Run VISION
```powershell
# Default: Main Control Console + FastMCP Server (:8765) + Web HUD Server (:8766)
.\.venv\Scripts\python.exe main.py

# Floating Commander HUD only
.\.venv\Scripts\python.exe main.py --hud

# Classic legacy Intro UI
.\.venv\Scripts\python.exe main.py --legacy
```

### 3. Connect an External AI Agent (MCP)
Add VISION to your MCP client configuration (e.g., Antigravity `mcp_config.json`) while VISION is running:

**Option A — Stdio Proxy (Recommended):**
```json
{
  "mcpServers": {
    "vision": {
      "command": "C:\\Projects\\VISION v1.71\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Projects\\VISION v1.71\\vision_mcp_stdio.py"],
      "env": {
        "VISION_MCP_URL": "http://127.0.0.1:8765/mcp"
      }
    }
  }
}
```

**Option B — Direct Streamable HTTP:**
- Endpoint: `http://127.0.0.1:8765/mcp`

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/
```

Covers Pydantic schema validation for all 33 visualization types & secret redaction, SQLite persistence & Developer Mode migration, spatial `LayoutEngine` empty-space/overlay placement & hover collision avoidance, hover-only tabbed bottom summary panel & always-on-top/hover-topmost window behavior, thread-safe FastMCP HTTP round-trips (93 tools), pooled `McpConnectionManager` & auth/size guards, incremental HUD rendering & event coalescing, `LocalWebAssetServer` asset caching & delivery, voice/visual engines (`max_images=7`, 1–10, prefix stripping & relevance filtering), `circular_scanner` telemetry UI, the Neural Command Center console redesign, source-aware HUDs / J.A.R.V.I.S. Browser HUDs (`tests/test_console_redesign.py`, `tests/test_source_aware_browser_hud.py`), contextual knowledge & knowledge graph overhaul, and Antigravity CLI integration (`tests/test_antigravity_cli_integration.py`, `tests/test_architecture_optimization.py`) — **103 tests** in `tests/`.

---

## Repository Layout

```text
vision/
├── app.py                     # Application bootstrap & runtime wiring
├── config.py                  # Server ports, paths & security settings
├── bridge/
│   ├── qt_bridge.py           # Thread-safe Qt command bridge + per-action metrics
│   └── handlers.py            # Modular MCP/worker action handlers
├── core/
│   ├── models.py              # Pydantic v2 contracts & validation
│   ├── layout_engine.py       # 9-zone multi-monitor spatial placement & caching
│   ├── payload_diff.py        # Structural payload diffing & digest helpers
│   ├── viz_manager.py         # Persistent HUD lifecycle & present_visualization
│   ├── workspace_manager.py   # Window registry & runtime state
│   └── storage.py             # Persistent WAL SQLite StateStore + CSV/JSON adapters
├── mcp_server/
│   ├── connection.py          # Persistent FastMCP Client pool & PooledProxyProvider
│   ├── session_registry.py    # Concurrent agent session & EventBus tracker
│   ├── server.py              # Background FastMCP HTTP server runner + ASGI guard
│   └── tools.py               # 93 MCP tools, batch ops, capabilities & prompt
├── providers/
│   └── antigravity/           # Native `agy` CLI detection, OAuth auth, models & NDJSON streaming
├── viz/
│   ├── viz_window.py          # Frameless translucent Qt WebEngine HUD window
│   ├── channel_adapter.py     # QWebChannel JS <-> Qt signal adapter
│   └── web_server.py          # Cached local static asset HTTP server (:8766)
├── ui/                        # Control console, Commander HUD, widgets, Browser, Toast, Theme
└── assets/web/                # Holographic shell, CSS, vendor libs & 33 JS renderer files (core + 32 viz types)
vision_mcp_stdio.py            # Persistent pooled stdio-to-HTTP FastMCP proxy
main.py / main_test.py         # Entry points
tests/                         # Pytest unit & integration suite
```

---

## Legacy v1.0 Demo & Credits
- Original Multi-Search Demo: [Watch v1.0 on YouTube](https://youtu.be/nlGrm84790Q?si=8hH3HKk0wAMNsDwk)
- Built by **Abhishek Verma** / **Verma AgentiX** ([vermaagentix.com](https://vermaagentix.com))
