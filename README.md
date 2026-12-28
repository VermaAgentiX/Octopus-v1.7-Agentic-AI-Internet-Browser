# OCTOPUS — J.A.R.V.I.S. like Agentic Visual Intelligence Platform

> **Model-Independent Spatial Holographic HUD & Multi-Search Desktop Environment powered by FastMCP, PySide6, and Qt WebEngine.**

Octopus transforms external AI agents (Google Antigravity / Gemini, Claude, OpenAI, Ollama, or any MCP-compatible client) into a **J.A.R.V.I.S.-style spatial visual intelligence experience**. The AI agent handles reasoning, research, and autonomous presentation planning—Octopus projects transparent, interactive holographic overlays directly onto your desktop while preserving its classic parallel multi-search browser, notes maker, voice input, and research history tools.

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
- **Chromeless Translucent Overlays**: Built with `Qt.FramelessWindowHint`, `Qt.WA_TranslucentBackground`, transparent `QWebEnginePage`, delicate cyan/turquoise/amber corner brackets, and **hover-only micro-controls** (drag grip, collapse, always-on-top pin, expand, close).
- **Optional Click-Through Mode**: Toggle `WindowTransparentForInput` per projection so ambient overlays let clicks pass straight to underlying desktop apps.
- **Spatial Layout Engine**: Positions projections across 9 non-overlapping peripheral and central zones (`center`, `top_center`, `top_left`, `top_right`, `left`, `right`, `bottom_left`, `bottom`, `bottom_right`) instead of forcing conventional tiled desktop grids.
- **13 Visualization Types**:
  - `circular_scanner` — Frameless rotating concentric rings, degree ticks, radar sweep, and clickable orbital metrics
  - `information` — Topic summary, key specs, collapsible sections, status/progress indicators, and cited sources
  - `comparison` — Multi-entity specification matrix with automatic lead scoring and progress bars
  - `chart` — Interactive Plotly charts (`bar`, `line`, `scatter`, `pie`, `area`, `radar`, `heatmap`)
  - `knowledge_graph` — Transparent Cytoscape node-edge explorer with filtering and relationship highlighting
  - `diagram` — Transparent Mermaid flowcharts, sequence, architecture, class, state, and ER diagrams
  - `timeline` — Interactive horizontal/vertical chronological rail with category filtering
  - `research` — Confidence gauge ring, verified/probable/disputed findings, and source links
  - `dashboard` — Composable KPI, chart, table, status, progress, and markdown grid
  - `code` — Multi-tab syntax-highlighted source viewer with highlighted lines
  - `image_gallery` — Responsive media grid with lightbox navigation and attribution
  - `webpage` — Managed Qt WebEngine browser pane
  - `custom_hud` — Agent-generated HTML/CSS/JS inside an origin-isolated `<iframe sandbox="allow-scripts">` with strict CSP and zero desktop bridge privileges

### Control Console & Classic Multi-Search Preserved
- **Main Control Console (`NexusConsoleWindow`)**: Command Deck, Active HUD Manager (`Focus`, `Collapse`, `Pin`, `Click-Through`, `Close`), Multi-Search Layout Designer, Search History & Bookmarks, FastMCP Uplink Telemetry, Holographic Settings (glass opacity, animations, scanlines, particles, low-GPU mode), and live System Activity Monitor.
- **Classic Octopus Workflows**: Parallel multi-engine search (`DuckDuckGo`, `Wikipedia`, `YouTube`, `Bing`, `Google`, `Google Images`, `ChatGPT Web`), floating Commander HUD (`--hud`), legacy Intro UI (`--legacy`), voice search, rich-text drag-and-drop Notes Maker, screenshot capture, and PDF export.

---

## System Architecture

```mermaid
flowchart LR
  Agent[External AI Agent\nAntigravity / Gemini / Claude / Ollama] -->|Streamable HTTP :8765/mcp\nor Stdio Proxy| MCP[FastMCP Server\noctopus/mcp_server/tools.py]
  MCP -->|Async Dispatch| Bridge[GuiCommandBridge\nQt QueuedConnection + Future]
  Bridge -->|Main Qt Thread| VM[VisualizationManager\noctopus/core/viz_manager.py]
  VM --> Layout[Spatial LayoutEngine\noctopus/core/layout_engine.py]
  VM --> Store[(SQLite StateStore\noctopus_state.db)]
  VM --> HUD[Frameless Translucent HUDs\nQWebEngineView + QWebChannel]
  HUD -->|Local HTTP :8766| Assets[LocalWebAssetServer\nHTML / CSS / JS Renderers]
```

### Thread Safety & Performance
- **Strict GUI Thread Isolation**: FastMCP runs in a dedicated background daemon thread (`McpServerRunner`). Every tool call crosses to the Qt main thread via `GuiCommandBridge` (`Qt.ConnectionType.QueuedConnection` + `concurrent.futures.Future`).
- **Shared Browser Profile**: All `VisualizationWindow` projections share a single hardened off-the-record `QWebEngineProfile` to minimize memory and GPU overhead.

---

## FastMCP Tool Reference (26 Tools)

| Category | Tools | Purpose |
|---|---|---|
| **Autonomous Orchestrator** | `present_visualization` | High-level single- or multi-panel spatial presentation with `layout="spatial"` / `"auto"`, `zone` hints, `emphasis`, `components`, and automatic `viz_id` deduplication |
| **HUD Projections** | `show_information`, `show_circular_scanner`, `show_comparison`, `show_dashboard`, `show_chart`, `show_knowledge_graph`, `show_diagram`, `show_timeline`, `show_research`, `show_code`, `show_image_gallery`, `show_webpage`, `show_custom_hud` | Create or replace specific holographic HUD types |
| **Lifecycle & Layout** | `update_visualization`, `close_visualization`, `close_all_visualizations`, `list_visualizations`, `get_visualization_status`, `arrange_workspace` | Live `merge`/`append`/`replace` updates, collapse/pin/click-through toggles, and workspace arrangement |
| **Telemetry & Alerts** | `get_application_status`, `get_octopus_status`, `get_active_windows`, `get_agent_connection_status`, `get_system_information`, `notify_user` | Inspect active windows, MCP call stats, host OS/RAM telemetry, and show animated toast alerts |

FastMCP also exposes:
- **Resource**: `octopus://presentation-capabilities`
- **Prompt**: `autonomous_presentation_guide`

---

## Quick Start

### 1. Create Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Run Octopus
```powershell
# Default: Main Control Console + FastMCP Server (:8765) + Web HUD Server (:8766)
.\.venv\Scripts\python.exe main.py

# Floating Commander HUD only
.\.venv\Scripts\python.exe main.py --hud

# Classic legacy Intro UI
.\.venv\Scripts\python.exe main.py --legacy
```

### 3. Connect an External AI Agent (MCP)
Add Octopus to your MCP client configuration (e.g., Antigravity `mcp_config.json`) while Octopus is running:

**Option A — Stdio Proxy (Recommended):**
```json
{
  "mcpServers": {
    "octopus": {
      "command": "C:\\Projects\\Octopus v1.71\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Projects\\Octopus v1.71\\octopus_mcp_stdio.py"],
      "env": {
        "OCTOPUS_MCP_URL": "http://127.0.0.1:8765/mcp"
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

Covers Pydantic schema & custom HUD sandbox validation, SQLite persistence, spatial `LayoutEngine` non-overlap guarantees, thread-safe FastMCP HTTP round-trips, `LocalWebAssetServer` asset delivery, and all MCP visualization tools.

---

## Repository Layout

```text
octopus/
├── app.py                     # Application bootstrap & bridge registration
├── config.py                  # Server ports, paths & security settings
├── bridge/qt_bridge.py        # Thread-safe Qt QueuedConnection command bridge
├── core/
│   ├── models.py              # Pydantic v2 contracts & validation
│   ├── layout_engine.py       # 9-zone spatial placement & tiling engine
│   ├── viz_manager.py         # Persistent HUD lifecycle & present_visualization
│   ├── workspace_manager.py   # Window registry & runtime state
│   └── storage.py             # SQLite StateStore + legacy CSV/JSON adapters
├── mcp_server/
│   ├── server.py              # Background FastMCP HTTP server runner
│   └── tools.py               # 26 MCP tools, capabilities resource & prompt
├── viz/
│   ├── viz_window.py          # Frameless translucent Qt WebEngine HUD window
│   ├── channel_adapter.py     # QWebChannel JS <-> Qt signal adapter
│   └── web_server.py          # Local static asset HTTP server (:8766)
├── ui/                        # Control console, Commander HUD, Browser, Toast, Theme
└── assets/web/                # Holographic shell, CSS, vendor libs & 13 JS renderers
octopus_mcp_stdio.py           # Stdio-to-HTTP FastMCP proxy
main.py / main_test.py         # Entry points
tests/                         # Pytest unit & integration suite
```

---

## Legacy v1.0 Demo & Credits
- Original Multi-Search Demo: [Watch v1.0 on YouTube](https://youtu.be/nlGrm84790Q?si=8hH3HKk0wAMNsDwk)
- Built by **Abhishek Verma** / **Verma AgentiX** ([vermaagentix.com](https://vermaagentix.com))
