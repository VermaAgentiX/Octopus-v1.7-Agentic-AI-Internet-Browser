"""FastMCP tool definitions for VISION Agentic Visual Intelligence Platform."""

from __future__ import annotations

import json
import time
from typing import Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from vision.bridge.qt_bridge import GuiCommandBridge
from vision.mcp_server.session_registry import AgentSessionRegistry
from vision.core.agent_intelligence import (
    AgentEventEnvelope,
    FindingVerificationState,
    PlanStepStatus,
    ToolCallStatus,
)
from vision.core.models import (
    ALL_VIZ_TYPES,
    ChartPayload,
    CircularScannerPayload,
    CodePayload,
    ComparisonPayload,
    CustomHudPayload,
    DashboardPayload,
    DensityState,
    DiagramPayload,
    ImageGalleryPayload,
    InformationPayload,
    KnowledgeGraphPayload,
    NotificationPayload,
    PatchMode,
    PresentVisualizationRequest,
    ResearchPayload,
    TimelinePayload,
    VizType,
    WebpagePayload,
    WindowGeometry,
    WindowMode,
    validate_viz_payload,
)


AUTONOMOUS_AGENT_INSTRUCTIONS = (
    "VISION is an Autonomous Contextual Knowledge Exploration & J.A.R.V.I.S.-style Spatial Holographic Visual Intelligence Platform "
    "(Developer Mode is enabled by default). YOU autonomously decide HOW many HUDs and WHICH visual perspectives to project.\n\n"
    "CONTEXTUAL KNOWLEDGE EXPLORATION STRATEGY (CRITICAL FOR BROAD LEARNING QUERIES):\n"
    "1. Classify User Intent First:\n"
    "   - BROAD LEARNING / EXPLORATORY QUERIES (e.g., 'What is a DC motor?', 'What is a tree?', 'What is an operating system?', "
    "'What is a transformer model?', 'Teach me electromagnetic induction'): Do NOT show only a definition + image gallery. "
    "Call `plan_contextual_knowledge` to identify the domain-specific knowledge dimensions (definition, principles, construction/structure, "
    "components, step-by-step working, types, equations/characteristics, comparisons, applications, limitations, relationships, and further learning). "
    "Research and verify key dimensions, publish `publish_agent_intent`, `publish_execution_plan`, and evidence-backed `publish_agent_finding`s, "
    "then call `get_knowledge_briefing` (or `present_visualization`) to project a non-redundant multi-HUD spatial learning experience "
    "(Overview `information`, Structural `diagram`/`architecture_map`, Relational `knowledge_graph`, Comparative `comparison`, Quantitative `chart`, "
    "Process `workflow_simulator`, Historical `timeline`, Evidence `research`).\n"
    "   - FOCUSED QUESTIONS (e.g., 'What is the formula for torque?', 'Calculate motor speed', 'Show me an image of a DC motor', "
    "'Compare DC and AC motors', 'Write Python code for motor control', 'What is the latest motor technology?'): "
    "Answer directly using 1 focused HUD (or a targeted comparison/code/visual/research HUD) without opening an unnecessary multi-HUD knowledge workspace.\n"
    "2. Presentation Quality Rules:\n"
    "   - Never repeat identical information across multiple HUDs; assign distinct dimensions to distinct HUD types.\n"
    "   - Never force irrelevant dimensions onto a domain (e.g., no electrical equations for trees; no biological reproduction for OSes).\n"
    "   - Support progressive 3-level disclosure (`level_1_overview` -> `level_2_detailed` -> `level_3_advanced`) via `expand_knowledge_dimension` and `explore_related_concept`.\n"
    "3. Adaptive Density & Spatial Zones: All HUDs start in COMPACT resting state and mechanically unfold on hover into EXPANDED "
    "(or MAXIMIZED). Distribute HUDs across the 9 zones ('center', 'top_center', 'top_left', 'top_right', 'left', 'right', 'bottom_left', 'bottom', 'bottom_right', or 'auto').\n"
    "   - When starting a brand-new user search or query directly via `present_visualization` (without `report_task_start` or `plan_contextual_knowledge`), "
    "pass `replace_existing=True` on the first presentation so previous HUDs are closed before showing the new HUDs.\n"
    "4. Reuse semantic `viz_id`s with `update_visualization`, `update_visualization_section`, `expand_visualization`, or `switch_visualization_type`.\n"
    "   - To display live website content in one or more J.A.R.V.I.S. Browser HUDs, use `show_webpage` (single site) or `show_webpages` (multiple tiled browser HUDs).\n"
    "5. VOICE SYNCHRONIZATION (J.A.R.V.I.S.): Call `report_task_start`, `report_task_progress`, and `announce_task_summary` for multi-step tasks.\n"
    "6. EVIDENCE & INTEGRITY: Never invent citations, equations, statistics, or progress; never mark a finding `VERIFIED` without supporting evidence/source; "
    "distinguish historical vs current information; and never expose private chain-of-thought.\n"
    "7. SOURCE ATTRIBUTION & FIRST-CLASS BROWSER HUD WORKFLOW (STRICT 1:1 HUD-SCOPED ROUTING):\n"
    "   - Attach `sources=[{'source_id', 'title', 'url', 'source', 'snippet', 'credibility', 'verified'}]` (and item-level `source_url`) to EVERY relevant HUD "
    "(`information`, `research`, `comparison`, `chart`, `dashboard`, `knowledge_graph`, `timeline`, `diagram`, `decision_matrix`, `document_viewer`, `code`). "
    "Clicking any source link in a HUD routes STRICTLY to that originating HUD's own dedicated Multi-Search Browser instance (1 originating HUD = 1 browser instance; "
    "multiple sources from the same HUD open as tabs in that browser; different HUDs never share a browser instance).\n"
    "   - Control Browser HUDs via `show_webpage`, `show_webpages`, `control_browser_hud` "
    "(pass `originating_hud_id` and `research_session_id` whenever operating on a HUD's dedicated browser; supports navigate, search, open, new_tab, switch_tab, close_tab, "
    "back, forward, reload, zoom, pin, collapse, expand, maximize, focus, close), `launch_multi_search`, `open_source_in_browser`, "
    "`get_browser_state`, and `get_hud_browser_registry` — never overwrite another HUD's browser association."
)


def create_mcp_server(
    bridge: GuiCommandBridge,
    command_timeout: float = 15.0,
    session_registry: AgentSessionRegistry | None = None,
) -> FastMCP:
    """Create and configure the FastMCP server bound to the GUI command bridge."""

    mcp = FastMCP(
        name="VISION Visual Intelligence",
        instructions=AUTONOMOUS_AGENT_INSTRUCTIONS,
    )

    async def _dispatch(action: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return await bridge.dispatch_async(action, payload, timeout=command_timeout)
        except ToolError:
            raise
        except Exception as exc:
            raise ToolError(f"Action '{action}' failed: {exc}") from exc

    @mcp.resource("vision://presentation-capabilities")
    def get_presentation_capabilities() -> str:
        """Describe available J.A.R.V.I.S. HUD visualization types, contextual knowledge tools, density states, and layouts."""
        return json.dumps(
            {
                "primary_orchestrator": "present_visualization",
                "browser_hud_tools": [
                    "show_webpage",
                    "show_webpages",
                    "control_browser_hud",
                    "launch_multi_search",
                    "get_browser_state",
                    "get_hud_browser_registry",
                    "open_source_in_browser",
                ],
                "source_attribution": {
                    "supported_on": "All information, research, comparison, chart, dashboard, knowledge_graph, timeline, diagram, decision_matrix, data_table, document_viewer, architecture_map, workflow_simulator, and code HUDs",
                    "click_behavior": "HUD-scoped 1:1 Browser routing — opens clicked source URLs as tabs inside the originating HUD's dedicated Multi-Search Browser instance",
                },
                "contextual_knowledge_tools": [
                    "plan_contextual_knowledge",
                    "get_knowledge_briefing",
                    "expand_knowledge_dimension",
                    "explore_related_concept",
                    "get_knowledge_coverage",
                    "expand_knowledge_cluster",
                    "collapse_knowledge_cluster",
                    "focus_knowledge_node",
                    "search_knowledge_nodes",
                    "filter_knowledge_graph",
                    "get_knowledge_graph_state",
                ],
                "knowledge_graph_layouts": ["auto", "hierarchical", "radial", "clustered", "breadthfirst", "cose"],
                "briefing_layers": [
                    "layer_1_overview",
                    "layer_2_fundamental",
                    "layer_3_functional",
                    "layer_4_practical",
                    "layer_5_broader_context",
                    "layer_6_continuation",
                ],
                "default_presentation_mode": "developer",
                "viz_type_count": len(ALL_VIZ_TYPES),
                "viz_types": list(ALL_VIZ_TYPES),
                "density_states": ["compact", "expanded", "maximized"],
                "layouts": ["auto", "spatial", "focus_left", "focus_right", "grid", "columns", "rows", "cascade"],
                "spatial_zones": ["auto", "center", "left", "right", "top_left", "top_center", "top_right", "bottom", "bottom_left", "bottom_right"],
                "emphasis_levels": ["primary", "secondary", "compact"],
                "component_kinds": ["status", "progress", "metrics", "table", "chart", "markdown"],
                "guidance": AUTONOMOUS_AGENT_INSTRUCTIONS,
            },
            indent=2,
        )

    @mcp.prompt()
    def autonomous_presentation_guide(user_query: str = "") -> str:
        """Generate an autonomous J.A.R.V.I.S. contextual knowledge & presentation planning prompt for any external agent."""
        focus = f"User query: {user_query}\n\n" if user_query else ""
        return (
            f"{focus}{AUTONOMOUS_AGENT_INSTRUCTIONS}\n\n"
            "If the query asks to understand or learn a broad subject, start by calling "
            "`plan_contextual_knowledge(query=...)` to inspect the domain and required dimensions, "
            "gather/verify facts, and then project the structured spatial briefing via `get_knowledge_briefing` "
            "or `present_visualization` with a clear `plan_summary`."
        )

    @mcp.tool()
    async def present_visualization(
        title: str,
        viz_type: VizType | None = None,
        content: dict[str, Any] | None = None,
        panels: list[dict[str, Any]] | None = None,
        plan_summary: str | None = None,
        layout: Literal["auto", "spatial", "grid", "focus_left", "focus_right", "columns", "rows", "cascade"] = "auto",
        components: list[dict[str, Any]] | None = None,
        sources: list[dict[str, str]] | None = None,
        interactions: dict[str, Any] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
        replace_existing: bool = False,
        update_existing: bool = True,
    ) -> dict[str, Any]:
        """Autonomously create or update a single or multi-panel J.A.R.V.I.S. HUD presentation.

        Use this as the primary high-level presentation tool when you decide how to visualize researched intelligence.
        Provide either `panels=[{'viz_type': ..., 'title': ..., 'content': {...}, 'emphasis': 'primary'|'secondary'|'compact', 'viz_id': ...}, ...]`
        for coordinated multi-window layouts, or `viz_type` + `content` for a single focused HUD window.
        """
        validated = PresentVisualizationRequest.model_validate(
            {
                "title": title,
                "plan_summary": plan_summary,
                "viz_type": viz_type,
                "content": content,
                "panels": panels or [],
                "layout": layout,
                "components": components or [],
                "sources": sources or [],
                "interactions": interactions or {},
                "viz_id": viz_id,
                "geometry": geometry,
                "window_mode": window_mode,
                "replace_existing": replace_existing,
                "update_existing": update_existing,
            }
        )
        return await _dispatch("viz.present", validated.model_dump())

    @mcp.tool()
    async def show_information(
        title: str,
        summary: str = "",
        sections: list[dict[str, Any]] | None = None,
        facts: list[dict[str, str]] | None = None,
        sources: list[dict[str, str]] | None = None,
        tags: list[str] | None = None,
        related_images: list[dict[str, str]] | None = None,
        content: dict[str, Any] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a rich structured holographic information HUD with sections, facts, images, tags, and sources."""
        validated = InformationPayload(
            summary=summary,
            sections=sections or [],
            facts=facts or [],
            sources=sources or [],
            tags=tags or [],
            related_images=related_images or [],
            content=content,
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "information",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_circular_scanner(
        title: str,
        core_title: str = "SYSTEM",
        core_value: str | int | float = "ONLINE",
        core_subtitle: str = "",
        status: str = "SCANNING",
        scan_mode: Literal["radar", "orbit", "rings", "telemetry"] = "orbit",
        metrics: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
        auto_close_ms: int | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a frameless circular J.A.R.V.I.S. holographic scanner with rotating rings and orbital metrics."""
        validated = CircularScannerPayload(
            core_title=core_title,
            core_value=core_value,
            core_subtitle=core_subtitle,
            status=status,
            scan_mode=scan_mode,
            metrics=metrics or [],
            tags=tags or [],
            auto_close_ms=auto_close_ms,
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "circular_scanner",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_dashboard(
        title: str,
        kpis: list[dict[str, Any]] | None = None,
        widgets: list[dict[str, Any]] | None = None,
        subtitle: str | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a multi-widget interactive dashboard with KPIs, charts, tables, and markdown panels."""
        validated = DashboardPayload(
            subtitle=subtitle,
            kpis=kpis or [],
            widgets=widgets or [],
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "dashboard",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_chart(
        title: str,
        series: list[dict[str, Any]],
        chart_type: Literal["bar", "line", "scatter", "pie", "area", "radar", "heatmap"] = "bar",
        x_label: str | None = None,
        y_label: str | None = None,
        layout_options: dict[str, Any] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Render an interactive Plotly chart (bar, line, scatter, pie, area, radar, heatmap)."""
        validated = ChartPayload(
            chart_type=chart_type,
            x_label=x_label,
            y_label=y_label,
            series=series,
            layout_options=layout_options or {},
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "chart",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_comparison(
        title: str,
        entities: list[dict[str, Any]],
        criteria: list[dict[str, Any]],
        values: dict[str, dict[str, Any]],
        verdict: str | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive side-by-side comparison matrix for products, GPUs, frameworks, or options."""
        validated = ComparisonPayload(
            entities=entities,
            criteria=criteria,
            values=values,
            verdict=verdict,
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "comparison",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_diagram(
        title: str,
        mermaid_code: str,
        diagram_type: Literal["flowchart", "sequence", "architecture", "class", "state", "er"] = "flowchart",
        caption: str | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Render an interactive Mermaid diagram (architecture, flowchart, sequence, class, state, ER) with zoom/pan."""
        validated = DiagramPayload(
            diagram_type=diagram_type,
            mermaid_code=mermaid_code,
            caption=caption,
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "diagram",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_knowledge_graph(
        title: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        layout: Literal[
            "auto",
            "hierarchical",
            "radial",
            "clustered",
            "cose",
            "breadthfirst",
            "circle",
            "grid",
        ] = "auto",
        density_mode: Literal["auto", "overview", "clustered", "full"] = "auto",
        initial_expanded_clusters: list[str] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Render an interactive hierarchical/clustered knowledge graph with label-collision avoidance and progressive disclosure."""
        validated = KnowledgeGraphPayload(
            nodes=nodes,
            edges=edges,
            layout=layout,
            density_mode=density_mode,
            initial_expanded_clusters=initial_expanded_clusters or [],
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "knowledge_graph",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_timeline(
        title: str,
        events: list[dict[str, Any]],
        orientation: Literal["vertical", "horizontal"] = "vertical",
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive historical or roadmap timeline with filterable categories and detail inspection."""
        validated = TimelinePayload(events=events, orientation=orientation)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "timeline",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_code(
        title: str,
        files: list[dict[str, Any]],
        active_file: str | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display syntax-highlighted multi-file source code with highlighted lines and annotations."""
        validated = CodePayload(files=files, active_file=active_file)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "code",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_image_gallery(
        title: str,
        images: list[dict[str, Any]],
        columns: int = 3,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive image gallery grid with lightbox zoom."""
        validated = ImageGalleryPayload(images=images, columns=columns)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "image_gallery",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_webpage(
        title: str,
        url: str,
        zoom: float = 0.85,
        pinned: bool = False,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Open a live webpage inside a J.A.R.V.I.S. Holographic Browser HUD window."""
        validated = WebpagePayload(url=url, zoom=zoom, pinned=pinned)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "webpage",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_webpages(
        pages: list[dict[str, Any]],
        layout: Literal["grid", "columns", "rows", "focus_left", "focus_right", "spatial"] = "grid",
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Open or update one or more J.A.R.V.I.S. Browser HUD instances with live website content and tile them cleanly.

        Each entry in `pages` accepts: `url` (required), optional `title`, `viz_id`, `zoom`, `pinned`, and `geometry`.
        """
        return await _dispatch(
            "viz.show_webpages",
            {
                "pages": pages,
                "layout": layout,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def open_source_in_browser(
        url: str,
        title: str = "",
        originating_hud_id: str | None = None,
        source_viz_id: str | None = None,
        source_id: str = "",
        research_session_id: str | None = None,
        originating_hud_title: str = "",
        new_window: bool = False,
    ) -> dict[str, Any]:
        """Open a verified source URL as a tab inside the originating HUD's dedicated Multi-Search Browser instance."""
        return await _dispatch(
            "browser.open_source",
            {
                "url": url,
                "title": title,
                "originating_hud_id": originating_hud_id,
                "source_viz_id": source_viz_id,
                "source_id": source_id,
                "research_session_id": research_session_id,
                "originating_hud_title": originating_hud_title,
                "new_window": new_window,
            },
        )

    @mcp.tool()
    async def control_browser_hud(
        action: Literal[
            "navigate",
            "search",
            "open",
            "new_tab",
            "switch_tab",
            "close_tab",
            "back",
            "forward",
            "reload",
            "zoom",
            "pin",
            "unpin",
            "collapse",
            "expand",
            "maximize",
            "restore",
            "focus",
            "close",
        ] = "navigate",
        viz_id: str | None = None,
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
        source_id: str = "",
        tab_id: str | None = None,
        tab_index: int | None = None,
        new_tab: bool = False,
        url: str | None = None,
        query: str | None = None,
        engine: Literal["duckduckgo", "wikipedia", "bing", "youtube", "google", "github", "arxiv"] = "duckduckgo",
        title: str | None = None,
        zoom: float | None = None,
        pinned: bool | None = None,
        collapsed: bool | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Control a HUD-scoped or standalone Browser HUD (navigate, search, tabs, history, zoom, pin, layout, close)."""
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "browser.control",
            {
                "action": action,
                "viz_id": viz_id,
                "originating_hud_id": originating_hud_id,
                "research_session_id": research_session_id,
                "source_id": source_id,
                "tab_id": tab_id,
                "tab_index": tab_index,
                "new_tab": new_tab,
                "url": url,
                "query": query,
                "engine": engine,
                "title": title,
                "zoom": zoom,
                "pinned": pinned,
                "collapsed": collapsed,
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def launch_multi_search(
        query: str,
        engines: list[str] | None = None,
        layout: Literal["grid", "columns", "rows", "focus_left", "focus_right", "spatial"] = "grid",
        window_mode: WindowMode | None = None,
        use_existing_browsers: bool = True,
    ) -> dict[str, Any]:
        """Execute a synchronized Multi-Search query across floating Browser HUDs (duckduckgo, wikipedia, bing, youtube, google, github, arxiv)."""
        return await _dispatch(
            "browser.multi_search",
            {
                "query": query,
                "engines": engines,
                "layout": layout,
                "window_mode": window_mode,
                "use_existing_browsers": use_existing_browsers,
            },
        )

    @mcp.tool()
    async def get_browser_state(
        viz_id: str | None = None,
        originating_hud_id: str | None = None,
        research_session_id: str | None = None,
        browser_id: str | None = None,
        include_content: bool = False,
    ) -> dict[str, Any]:
        """Inspect live Browser HUD state (URL, title, tabs, history, HUD-to-browser registry, optional page text/links)."""
        return await _dispatch(
            "browser.state",
            {
                "viz_id": viz_id,
                "originating_hud_id": originating_hud_id,
                "research_session_id": research_session_id,
                "browser_id": browser_id,
                "include_content": include_content,
            },
        )

    @mcp.tool()
    async def get_hud_browser_registry(
        research_session_id: str | None = None,
    ) -> dict[str, Any]:
        """Inspect the centralized 1:1 HUD-to-Browser instance registry (optionally filtered by research_session_id)."""
        return await _dispatch(
            "browser.registry",
            {
                "research_session_id": research_session_id,
            },
        )

    @mcp.tool()
    async def show_research(
        title: str,
        summary: str = "",
        query: str = "",
        findings: list[dict[str, Any]] | None = None,
        results: list[dict[str, Any]] | None = None,
        related_topics: list[str] | None = None,
        overall_confidence: float | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a Research HUD with search results, verified findings, confidence gauge, and related topics."""
        validated = ResearchPayload(
            query=query,
            summary=summary,
            findings=findings or [],
            results=results or [],
            related_topics=related_topics or [],
            overall_confidence=overall_confidence,
        )
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "research",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_custom_hud(
        title: str,
        html: str,
        css: str = "",
        js: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a sandboxed custom HTML/CSS/JS holographic widget inside an origin-isolated iframe."""
        validated = CustomHudPayload(html=html, css=css, js=js, sandboxed=True)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": "custom_hud",
                "title": title,
                "payload": validated.model_dump(),
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    async def _create_typed_viz(
        viz_type: VizType,
        title: str,
        raw_payload: dict[str, Any],
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        clean = validate_viz_payload(viz_type, raw_payload)
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        return await _dispatch(
            "viz.create",
            {
                "viz_id": viz_id,
                "viz_type": viz_type,
                "title": title,
                "payload": clean,
                "geometry": geo.model_dump() if geo else None,
                "window_mode": window_mode,
            },
        )

    @mcp.tool()
    async def show_agent_intent(
        title: str,
        interpreted_intent: str,
        user_request: str = "",
        main_objective: str = "",
        category: str = "research",
        execution_mode: str = "autonomous",
        expected_deliverables: list[str] | None = None,
        required_capabilities: list[str] | None = None,
        constraints: list[str] | None = None,
        intent_changes: list[dict[str, Any]] | None = None,
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display agent objective, category, execution mode, and intent revision history."""
        return await _create_typed_viz(
            "agent_intent",
            title,
            {
                "task_id": task_id,
                "user_request": user_request,
                "interpreted_intent": interpreted_intent,
                "main_objective": main_objective,
                "category": category,
                "execution_mode": execution_mode,
                "expected_deliverables": expected_deliverables or [],
                "required_capabilities": required_capabilities or [],
                "constraints": constraints or [],
                "intent_changes": intent_changes or [],
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_execution_plan(
        title: str,
        steps: list[dict[str, Any]],
        plan_note: str = "",
        progress_percent: float | None = None,
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive execution plan with step statuses, dependencies, and progress."""
        return await _create_typed_viz(
            "execution_plan",
            title,
            {"task_id": task_id, "steps": steps, "plan_note": plan_note, "progress_percent": progress_percent},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_agent_activity(
        title: str,
        activities: list[dict[str, Any]],
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a live filterable stream of tool invocations, operations, durations, and statuses."""
        return await _create_typed_viz(
            "agent_activity",
            title,
            {"task_id": task_id, "activities": activities},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_context_explorer(
        title: str,
        items: list[dict[str, Any]],
        filter_query: str = "",
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display selected context files, docs, and conversation references with selection rationale."""
        return await _create_typed_viz(
            "context_explorer",
            title,
            {"task_id": task_id, "items": items, "filter_query": filter_query},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_agent_neural_graph(
        title: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        active_path: list[str] | None = None,
        layout: Literal["cose", "breadthfirst", "circle", "grid"] = "breadthfirst",
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive agent task/tool dependency graph with active execution path highlighting."""
        return await _create_typed_viz(
            "agent_neural_graph",
            title,
            {"task_id": task_id, "nodes": nodes, "edges": edges, "active_path": active_path or [], "layout": layout},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_terminal(
        title: str,
        entries: list[dict[str, Any]],
        auto_scroll: bool = True,
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a live filterable execution log with structured logs, warnings, errors, and copy."""
        return await _create_typed_viz(
            "terminal",
            title,
            {"task_id": task_id, "entries": entries, "auto_scroll": auto_scroll},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_agent_performance(
        title: str,
        task_duration_ms: float | None = None,
        model: str = "",
        provider: str = "",
        token_usage: dict[str, int] | None = None,
        throughput_tps: float | None = None,
        tool_latencies: list[dict[str, Any]] | None = None,
        system_metrics: dict[str, Any] | None = None,
        task_id: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display agent execution metrics: task duration, tool latency chart, token usage, and model info."""
        return await _create_typed_viz(
            "agent_performance",
            title,
            {
                "task_id": task_id,
                "task_duration_ms": task_duration_ms,
                "model": model,
                "provider": provider,
                "token_usage": token_usage or {},
                "throughput_tps": throughput_tps,
                "tool_latencies": tool_latencies or [],
                "system_metrics": system_metrics or {},
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_api_explorer(
        title: str,
        endpoints: list[dict[str, Any]],
        base_url: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display API endpoints, HTTP methods, request/response structures, status codes, and latency."""
        return await _create_typed_viz(
            "api_explorer",
            title,
            {"base_url": base_url, "endpoints": endpoints},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_database_explorer(
        title: str,
        tables: list[dict[str, Any]],
        engine: str = "sqlite",
        database_name: str = "",
        relationships: list[dict[str, Any]] | None = None,
        query: str = "",
        query_columns: list[str] | None = None,
        query_rows: list[Any] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display database tables, relationships, schemas, and sanitized query results (credentials redacted)."""
        return await _create_typed_viz(
            "database_explorer",
            title,
            {
                "engine": engine,
                "database_name": database_name,
                "tables": tables,
                "relationships": relationships or [],
                "query": query,
                "query_columns": query_columns or [],
                "query_rows": query_rows or [],
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_file_explorer(
        title: str,
        files: list[dict[str, Any]],
        root_path: str = "",
        selected_path: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display project files, directories, change statuses, and inline file inspection."""
        return await _create_typed_viz(
            "file_explorer",
            title,
            {"root_path": root_path, "files": files, "selected_path": selected_path},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_code_diff(
        title: str,
        files: list[dict[str, Any]],
        active_file: str | None = None,
        summary: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display side-by-side or unified code diff with approval and rejection controls."""
        return await _create_typed_viz(
            "code_diff",
            title,
            {"files": files, "active_file": active_file, "summary": summary},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_debugger(
        title: str,
        message: str,
        error_type: str = "Exception",
        severity: Literal["error", "warning", "critical"] = "error",
        frames: list[dict[str, Any]] | None = None,
        traceback: str = "",
        variables: dict[str, Any] | None = None,
        suggestion: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display interactive stack traces, highlighted source lines, locals, and fix hints."""
        return await _create_typed_viz(
            "debugger",
            title,
            {
                "error_type": error_type,
                "message": message,
                "severity": severity,
                "frames": frames or [],
                "traceback": traceback,
                "variables": variables or {},
                "suggestion": suggestion,
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_architecture_map(
        title: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        layout: Literal["cose", "breadthfirst", "circle", "grid"] = "breadthfirst",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display interactive module, component, dependency, and protocol architecture map."""
        return await _create_typed_viz(
            "architecture_map",
            title,
            {"nodes": nodes, "edges": edges, "layout": layout},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_network_monitor(
        title: str,
        requests: list[dict[str, Any]],
        throughput_kbps: float | None = None,
        active_connections: int = 0,
        error_rate_pct: float = 0.0,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display active network requests, endpoints, response times, throughput, and connection states."""
        return await _create_typed_viz(
            "network_monitor",
            title,
            {
                "requests": requests,
                "throughput_kbps": throughput_kbps,
                "active_connections": active_connections,
                "error_rate_pct": error_rate_pct,
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_data_table(
        title: str,
        columns: list[dict[str, Any]],
        rows: list[dict[str, Any]],
        page_size: int = 15,
        searchable: bool = True,
        default_sort: str | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display a sortable, filterable, searchable, paginated table with column selection."""
        return await _create_typed_viz(
            "data_table",
            title,
            {
                "columns": columns,
                "rows": rows,
                "page_size": page_size,
                "searchable": searchable,
                "default_sort": default_sort,
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_geospatial_map(
        title: str,
        markers: list[dict[str, Any]] | None = None,
        routes: list[dict[str, Any]] | None = None,
        center: dict[str, Any] | None = None,
        zoom: float = 5.0,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display validated geographic locations, routes, and coordinate markers."""
        return await _create_typed_viz(
            "geospatial_map",
            title,
            {"center": center, "zoom": zoom, "markers": markers or [], "routes": routes or []},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_workflow_simulator(
        title: str,
        states: list[dict[str, Any]],
        transitions: list[dict[str, Any]],
        workflow_name: str = "",
        initial_state: str = "",
        active_state: str = "",
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display an interactive workflow state simulator with play, pause, reset, and step inspection."""
        return await _create_typed_viz(
            "workflow_simulator",
            title,
            {
                "workflow_name": workflow_name or title,
                "states": states,
                "transitions": transitions,
                "initial_state": initial_state,
                "active_state": active_state,
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_document_viewer(
        title: str,
        sections: list[dict[str, Any]],
        document_title: str = "",
        source_url: str | None = None,
        author: str = "",
        published_at: str = "",
        summary: str = "",
        citations: list[dict[str, Any]] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display extracted document content, section outline, citations, and source references."""
        return await _create_typed_viz(
            "document_viewer",
            title,
            {
                "document_title": document_title or title,
                "source_url": source_url,
                "author": author,
                "published_at": published_at,
                "summary": summary,
                "sections": sections,
                "citations": citations or [],
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_media_inspector(
        title: str,
        items: list[dict[str, Any]],
        active_index: int = 0,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display images with pixel dimensions, metadata, zoom, and inspection grid."""
        return await _create_typed_viz(
            "media_inspector",
            title,
            {"items": items, "active_index": active_index},
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def show_decision_matrix(
        title: str,
        alternatives: list[dict[str, Any]],
        criteria: list[dict[str, Any]],
        scores: dict[str, dict[str, Any]],
        measured_fields: list[str] | None = None,
        estimated_fields: list[str] | None = None,
        recommendation: str = "",
        trade_offs: list[str] | None = None,
        viz_id: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Display weighted decision matrix distinguishing measured values from agent estimates."""
        return await _create_typed_viz(
            "decision_matrix",
            title,
            {
                "alternatives": alternatives,
                "criteria": criteria,
                "scores": scores,
                "measured_fields": measured_fields or [],
                "estimated_fields": estimated_fields or [],
                "recommendation": recommendation,
                "trade_offs": trade_offs or [],
            },
            viz_id,
            geometry,
            window_mode,
        )

    @mcp.tool()
    async def expand_visualization(
        viz_id: str,
        state: DensityState = "expanded",
    ) -> dict[str, Any]:
        """Expand or adjust density state ('compact', 'expanded', 'maximized') for an active HUD."""
        return await _dispatch("viz.expand", {"viz_id": viz_id, "state": state})

    @mcp.tool()
    async def collapse_visualization(viz_id: str) -> dict[str, Any]:
        """Collapse an active HUD window to its compact header bar."""
        return await _dispatch("viz.state", {"viz_id": viz_id, "collapsed": True})

    @mcp.tool()
    async def pin_visualization(viz_id: str, pinned: bool = True) -> dict[str, Any]:
        """Pin or unpin an active HUD window as always-on-top."""
        return await _dispatch("viz.state", {"viz_id": viz_id, "pinned": pinned})

    @mcp.tool()
    async def switch_visualization_type(
        viz_id: str,
        new_viz_type: VizType,
        payload: dict[str, Any] | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Switch an active HUD window to a different visualization type in place."""
        return await _dispatch(
            "viz.switch_type",
            {"viz_id": viz_id, "new_viz_type": new_viz_type, "payload": payload, "title": title},
        )

    @mcp.tool()
    async def update_visualization_section(
        viz_id: str,
        section_key: str,
        content: Any,
        mode: PatchMode = "merge",
    ) -> dict[str, Any]:
        """Update an individual section or field inside an active visualization."""
        return await _dispatch(
            "viz.update_section",
            {"viz_id": viz_id, "section_key": section_key, "content": content, "mode": mode},
        )

    @mcp.tool()
    async def filter_visualization(
        viz_id: str,
        query: str = "",
        filters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Filter items inside an active visualization HUD by query or key-value filters."""
        return await _dispatch(
            "viz.filter",
            {"viz_id": viz_id, "query": query, "filters": filters or {}},
        )

    @mcp.tool()
    async def get_presentation_capabilities() -> dict[str, Any]:
        """Inspect all available visualization types, density states, HUD categories, and active mode."""
        return await _dispatch("viz.capabilities", {})

    @mcp.tool()
    async def update_visualization(
        viz_id: str,
        payload: dict[str, Any] | None = None,
        mode: PatchMode = "merge",
        title: str | None = None,
        geometry: dict[str, float | int | str] | None = None,
        focus: bool = True,
        collapsed: bool | None = None,
        pinned: bool | None = None,
        visible: bool | None = None,
        click_through: bool | None = None,
    ) -> dict[str, Any]:
        """Update an existing visualization window by viz_id (merge, append, replace, or window state)."""
        geo = WindowGeometry.model_validate(geometry) if geometry else None
        res = await _dispatch(
            "viz.update",
            {
                "viz_id": viz_id,
                "mode": mode,
                "title": title,
                "payload": payload or {},
                "geometry": geo.model_dump() if geo else None,
                "focus": focus,
            },
        )
        if any(v is not None for v in (collapsed, pinned, visible, click_through)):
            state_res = await _dispatch(
                "viz.state",
                {
                    "viz_id": viz_id,
                    "collapsed": collapsed,
                    "pinned": pinned,
                    "visible": visible,
                    "click_through": click_through,
                },
            )
            res["window_state"] = state_res
        return res

    @mcp.tool()
    async def close_visualization(
        viz_id: str | None = None,
        close_all: bool = False,
    ) -> dict[str, Any]:
        """Close a specific visualization window by viz_id or close all visualization windows."""
        return await _dispatch(
            "viz.close",
            {"viz_id": viz_id, "close_all": close_all},
        )

    @mcp.tool()
    async def close_all_visualizations() -> dict[str, Any]:
        """Close every active visualization HUD window."""
        return await _dispatch("viz.close", {"close_all": True})

    @mcp.tool()
    async def list_visualizations(include_payloads: bool = False) -> dict[str, Any]:
        """List all currently active visualization HUD windows, their IDs, states, and geometries."""
        return await _dispatch("viz.list", {"include_payloads": include_payloads})

    @mcp.tool()
    async def get_visualization_status(
        viz_id: str,
        include_payload: bool = False,
    ) -> dict[str, Any]:
        """Get live geometry, version, visibility, collapse, and pin state for a single visualization."""
        return await _dispatch(
            "viz.status",
            {"viz_id": viz_id, "include_payload": include_payload},
        )

    @mcp.tool()
    async def arrange_workspace(
        layout: Literal["grid", "focus_left", "focus_right", "columns", "rows", "cascade"] = "grid",
        placements: list[dict[str, Any]] | None = None,
        include_browsers: bool = True,
    ) -> dict[str, Any]:
        """Intelligently arrange/tile open visualizations and browsers to fit the user's screen.

        Supports preset layouts ('grid', 'focus_left', 'focus_right', 'columns', 'rows', 'cascade')
        or custom normalized placements: [{'viz_id': '...', 'x_pct': 0.0, 'y_pct': 0.0, 'w_pct': 0.5, 'h_pct': 1.0}].
        """
        return await _dispatch(
            "viz.arrange",
            {
                "layout": layout,
                "placements": placements,
                "include_browsers": include_browsers,
            },
        )

    @mcp.tool()
    async def get_application_status(include_payloads: bool = False) -> dict[str, Any]:
        """Return VISION application state, active visualization IDs, geometries, and classic browsers."""
        return await _dispatch("app.status", {"include_payloads": include_payloads})

    @mcp.tool()
    async def get_vision_status(include_payloads: bool = False) -> dict[str, Any]:
        """Return full VISION J.A.R.V.I.S. platform status, active HUDs, and browser state."""
        return await _dispatch("app.status", {"include_payloads": include_payloads})

    @mcp.tool()
    async def get_active_windows() -> dict[str, Any]:
        """Return active holographic visualization windows and classic search browser windows."""
        status = await _dispatch("app.status", {"include_payloads": False})
        return {
            "ok": True,
            "visualizations": status.get("visualizations", []),
            "classic_browsers": status.get("classic_browsers", []),
            "available_bounds": status.get("available_bounds", {}),
        }

    @mcp.tool()
    async def get_agent_connection_status() -> dict[str, Any]:
        """Return FastMCP server status, active uplink URL, call counters, session telemetry, and tool metrics."""
        status = await _dispatch("app.agent_status", {})
        if session_registry is not None:
            status["sessions"] = session_registry.list_sessions()
        return status

    @mcp.tool()
    async def batch_visualization_ops(
        operations: list[dict[str, Any]],
        stop_on_error: bool = False,
    ) -> dict[str, Any]:
        """Execute multiple visualization operations (create, update, update_section, expand, collapse, pin, filter, switch_type, close) in a single MCP round-trip."""
        t0 = time.perf_counter()
        results: list[dict[str, Any]] = []
        succeeded = 0
        failed = 0

        for idx, raw_op in enumerate(operations or []):
            op_name = str(raw_op.get("op") or raw_op.get("action") or "").strip().lower()
            try:
                if op_name == "create":
                    viz_type = raw_op.get("viz_type")
                    title = str(raw_op.get("title") or "Untitled HUD")
                    raw_payload = dict(raw_op.get("payload") or raw_op.get("content") or {})
                    if viz_type:
                        validate_viz_payload(viz_type, raw_payload)
                    geo_raw = raw_op.get("geometry")
                    geo = WindowGeometry.model_validate(geo_raw) if geo_raw else None
                    res = await _dispatch(
                        "viz.create",
                        {
                            "viz_id": raw_op.get("viz_id"),
                            "viz_type": viz_type,
                            "title": title,
                            "payload": raw_payload,
                            "geometry": geo.model_dump() if geo else None,
                            "window_mode": raw_op.get("window_mode"),
                        },
                    )
                elif op_name == "update":
                    geo_raw = raw_op.get("geometry")
                    geo = WindowGeometry.model_validate(geo_raw) if geo_raw else None
                    res = await _dispatch(
                        "viz.update",
                        {
                            "viz_id": raw_op["viz_id"],
                            "mode": raw_op.get("mode", "merge"),
                            "title": raw_op.get("title"),
                            "payload": raw_op.get("payload") or {},
                            "geometry": geo.model_dump() if geo else None,
                            "focus": bool(raw_op.get("focus", False)),
                        },
                    )
                elif op_name == "update_section":
                    res = await _dispatch(
                        "viz.update_section",
                        {
                            "viz_id": raw_op["viz_id"],
                            "section_key": str(raw_op["section_key"]),
                            "content": raw_op.get("content"),
                            "mode": raw_op.get("mode", "merge"),
                        },
                    )
                elif op_name in {"expand", "compact", "maximized"}:
                    target_state = raw_op.get("state") or ("expanded" if op_name == "expand" else op_name)
                    res = await _dispatch(
                        "viz.expand",
                        {"viz_id": raw_op["viz_id"], "state": target_state},
                    )
                elif op_name == "collapse":
                    res = await _dispatch(
                        "viz.state",
                        {"viz_id": raw_op["viz_id"], "collapsed": bool(raw_op.get("collapsed", True))},
                    )
                elif op_name == "pin":
                    res = await _dispatch(
                        "viz.state",
                        {"viz_id": raw_op["viz_id"], "pinned": bool(raw_op.get("pinned", True))},
                    )
                elif op_name == "filter":
                    res = await _dispatch(
                        "viz.filter",
                        {
                            "viz_id": raw_op["viz_id"],
                            "query": str(raw_op.get("query") or ""),
                            "filters": raw_op.get("filters") or {},
                        },
                    )
                elif op_name == "switch_type":
                    res = await _dispatch(
                        "viz.switch_type",
                        {
                            "viz_id": raw_op["viz_id"],
                            "new_viz_type": raw_op["new_viz_type"],
                            "payload": raw_op.get("payload"),
                            "title": raw_op.get("title"),
                        },
                    )
                elif op_name == "close":
                    res = await _dispatch(
                        "viz.close",
                        {
                            "viz_id": raw_op.get("viz_id"),
                            "close_all": bool(raw_op.get("close_all", False)),
                        },
                    )
                else:
                    raise ValueError(f"Unsupported batch operation '{op_name}'")

                ok = bool(res.get("ok", True)) if isinstance(res, dict) else True
                if ok:
                    succeeded += 1
                else:
                    failed += 1
                results.append({"index": idx, "op": op_name, "ok": ok, "result": res})
                if not ok and stop_on_error:
                    break
            except Exception as exc:
                failed += 1
                results.append({"index": idx, "op": op_name or "unknown", "ok": False, "error": str(exc)})
                if stop_on_error:
                    break

        return {
            "ok": failed == 0,
            "executed": len(results),
            "succeeded": succeeded,
            "failed": failed,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "results": results,
        }

    @mcp.tool()
    async def get_system_information() -> dict[str, Any]:
        """Return host OS, CPU cores, memory load, display bounds, and active HUD settings."""
        return await _dispatch("app.system_info", {})

    @mcp.tool()
    async def notify_user(
        message: str,
        title: str = "VISION // J.A.R.V.I.S.",
        level: Literal["info", "success", "warning", "error"] = "info",
        duration_ms: int = 4500,
    ) -> dict[str, Any]:
        """Display an animated holographic J.A.R.V.I.S. notification banner on the user's desktop."""
        validated = NotificationPayload(
            title=title,
            message=message,
            level=level,
            duration_ms=duration_ms,
        )
        return await _dispatch("app.notify", validated.model_dump())

    @mcp.tool()
    async def report_task_start(
        user_request: str,
        plan_summary: str = "",
        task_id: str | None = None,
        show_hud: bool = False,
        announce: bool = True,
        language: Literal["auto", "en", "hi"] = "auto",
    ) -> dict[str, Any]:
        """Initialize J.A.R.V.I.S. task context and speak a short acknowledgment."""
        return await _dispatch(
            "voice.task_start",
            {
                "user_request": user_request,
                "plan_summary": plan_summary,
                "task_id": task_id,
                "show_hud": show_hud,
                "announce": announce,
                "language": language,
            },
        )

    @mcp.tool()
    async def report_task_progress(
        action: str,
        result: str | None = None,
        hud_title: str | None = None,
        viz_type: str | None = None,
        success: bool = True,
        important: bool = False,
        announce: bool = True,
    ) -> dict[str, Any]:
        """Record a real task progress step and optionally speak a concise context-aware update."""
        return await _dispatch(
            "voice.task_progress",
            {
                "action": action,
                "result": result,
                "hud_title": hud_title,
                "viz_type": viz_type,
                "success": success,
                "important": important,
                "announce": announce,
            },
        )

    @mcp.tool()
    async def announce_task_summary(
        user_request: str = "",
        final_response: str = "",
        important_results: list[str] | None = None,
        completed_actions: list[str] | None = None,
        failed_actions: list[str] | None = None,
        task_status: Literal["completed", "partial", "failed"] = "completed",
        spoken_summary: str | None = None,
        language: Literal["auto", "en", "hi"] = "auto",
    ) -> dict[str, Any]:
        """Speak an intelligent 10-25s J.A.R.V.I.S. summary after the final HUD appears."""
        return await _dispatch(
            "voice.task_complete",
            {
                "user_request": user_request,
                "final_response": final_response,
                "important_results": important_results or [],
                "completed_actions": completed_actions or [],
                "failed_actions": failed_actions or [],
                "task_status": task_status,
                "spoken_summary": spoken_summary,
                "language": language,
            },
        )

    @mcp.tool()
    async def speak_update(
        message: str,
        priority: Literal["low", "medium", "high", "final"] = "medium",
        language: Literal["auto", "en", "hi"] = "auto",
    ) -> dict[str, Any]:
        """Queue a spoken J.A.R.V.I.S. voice update with priority ('low', 'medium', 'high', 'final')."""
        return await _dispatch(
            "voice.speak",
            {"message": message, "priority": priority, "language": language},
        )

    @mcp.tool()
    async def stop_voice() -> dict[str, Any]:
        """Immediately stop active J.A.R.V.I.S. speech and clear the voice queue."""
        return await _dispatch("voice.stop", {})

    @mcp.tool()
    async def get_voice_status() -> dict[str, Any]:
        """Return J.A.R.V.I.S. voice settings, speaking state, queue depth, and active task context."""
        return await _dispatch("voice.status", {})

    @mcp.tool()
    async def evaluate_visual_context(
        user_request: str,
        target_id: str = "*",
        entities: list[str] | None = None,
        search_results: list[dict[str, Any]] | None = None,
        page_urls: list[str] | None = None,
        final_response: str = "",
    ) -> dict[str, Any]:
        """Evaluate whether contextual images aid comprehension and load verified visuals into HUDs."""
        return await _dispatch(
            "visual.evaluate",
            {
                "user_request": user_request,
                "target_id": target_id,
                "entities": entities or [],
                "search_results": search_results or [],
                "page_urls": page_urls or [],
                "final_response": final_response,
            },
        )

    @mcp.tool()
    async def get_visual_status() -> dict[str, Any]:
        """Return intelligent visual engine settings and image cache statistics."""
        return await _dispatch("visual.status", {})

    @mcp.tool()
    async def get_pending_user_requests(clear: bool = True) -> dict[str, Any]:
        """Fetch user questions typed into the VISION bottom Commander searchbar for MCP agents."""
        return await _dispatch("agent.pending_requests", {"clear": clear})

    @mcp.tool()
    async def ask_vision_agent(query: str) -> dict[str, Any]:
        """Submit a user query to VISION's configured AI Agent Orchestrator (Gemini/OpenAI/Ollama/MCP)."""
        return await _dispatch("agent.ask", {"query": query, "source": "mcp"})

    # --- Real-Time Agent Intelligence Reporting & Inspection Tools ---

    async def _publish_intel(
        *,
        task_id: str,
        event_type: str,
        payload: dict[str, Any],
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        env_data: dict[str, Any] = {
            "task_id": task_id,
            "session_id": session_id,
            "event_type": event_type,
            "sequence_number": sequence_number,
            "source": source,
            "payload": payload,
        }
        if event_id:
            env_data["event_id"] = event_id
        env = AgentEventEnvelope.model_validate(env_data)
        return await _dispatch("intel.envelope", env.model_dump())

    @mcp.tool()
    async def publish_agent_intent(
        task_id: str,
        user_request: str,
        interpreted_intent: str,
        main_objective: str = "",
        expected_deliverables: list[str] | None = None,
        category: str = "research",
        execution_mode: str = "parallel_search_and_llm",
        required_capabilities: list[str] | None = None,
        constraints: list[str] | None = None,
        info_needed: list[str] | None = None,
        recommended_huds: list[str] | None = None,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Publish or revise the agent's user-facing understanding of the task."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="intent",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "user_request": user_request,
                "interpreted_intent": interpreted_intent,
                "main_objective": main_objective,
                "expected_deliverables": expected_deliverables or [],
                "category": category,
                "execution_mode": execution_mode,
                "required_capabilities": required_capabilities or [],
                "constraints": constraints or [],
                "info_needed": info_needed or [],
                "recommended_huds": recommended_huds or [],
            },
        )

    @mcp.tool()
    async def publish_execution_plan(
        task_id: str,
        steps: list[dict[str, Any]],
        plan_note: str = "",
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Publish or update the user-facing execution plan steps and dependencies."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="plan",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={"steps": steps, "plan_note": plan_note},
        )

    @mcp.tool()
    async def publish_context_selected(
        task_id: str,
        items: list[dict[str, Any]],
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Report context sources (files, docs, search results, conversation refs) selected for the task."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="context_selected",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={"items": items},
        )

    @mcp.tool()
    async def publish_context_updated(
        task_id: str,
        items: list[dict[str, Any]] | None = None,
        remove_ids: list[str] | None = None,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Add, update, or deactivate context items during execution."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="context_updated",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={"items": items or [], "remove_ids": remove_ids or []},
        )

    @mcp.tool()
    async def publish_tool_activity(
        task_id: str,
        tool_name: str,
        call_id: str | None = None,
        mcp_server: str = "vision",
        purpose: str = "",
        input_summary: str = "",
        output_summary: str = "",
        status: ToolCallStatus = "running",
        duration_ms: float | None = None,
        error: str = "",
        retry_count: int = 0,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Report start, retry, completion, or failure of a real tool invocation (correlated by call_id)."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="tool_activity",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "call_id": call_id,
                "tool_name": tool_name,
                "mcp_server": mcp_server,
                "purpose": purpose,
                "input_summary": input_summary,
                "output_summary": output_summary,
                "status": status,
                "duration_ms": duration_ms,
                "error": error,
                "retry_count": retry_count,
            },
        )

    @mcp.tool()
    async def publish_agent_finding(
        task_id: str,
        title: str,
        summary: str = "",
        source_name: str = "",
        source_url: str = "",
        evidence: str = "",
        verification_status: FindingVerificationState = "PRELIMINARY",
        confidence: float | None = None,
        finding_id: str | None = None,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Publish an evidence-backed finding discovered during execution."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="finding",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "finding_id": finding_id,
                "title": title,
                "summary": summary,
                "source": source_name,
                "source_url": source_url,
                "evidence": evidence,
                "verification_status": verification_status,
                "confidence": confidence,
            },
        )

    @mcp.tool()
    async def publish_agent_progress(
        task_id: str,
        stage: str,
        message: str,
        step_id: str | None = None,
        step_status: PlanStepStatus | None = None,
        token_usage: dict[str, int] | None = None,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Report a meaningful stage transition or step progress update."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="progress",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "stage": stage,
                "message": message,
                "step_id": step_id,
                "step_status": step_status,
                "token_usage": token_usage,
            },
        )

    @mcp.tool()
    async def publish_agent_error(
        task_id: str,
        error: str,
        recoverable: bool = True,
        recovery_action: str = "",
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Report an execution error and any recovery action taken."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="error",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "error": error,
                "recoverable": recoverable,
                "recovery_action": recovery_action,
            },
        )

    @mcp.tool()
    async def publish_agent_completion(
        task_id: str,
        final_summary: str,
        status: Literal["completed", "partial", "failed"] = "completed",
        completed_objectives: list[str] | None = None,
        incomplete_objectives: list[str] | None = None,
        sources: list[dict[str, str]] | None = None,
        token_usage: dict[str, int] | None = None,
        session_id: str = "default",
        sequence_number: int = 0,
        source: str = "mcp_agent",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Mark the task completed/partial/failed with final summary and source citations."""
        return await _publish_intel(
            task_id=task_id,
            session_id=session_id,
            event_type="completion",
            sequence_number=sequence_number,
            source=source,
            event_id=event_id,
            payload={
                "final_summary": final_summary,
                "status": status,
                "completed_objectives": completed_objectives,
                "incomplete_objectives": incomplete_objectives,
                "sources": sources,
                "token_usage": token_usage,
            },
        )

    @mcp.tool()
    async def get_agent_activity_state(task_id: str | None = None) -> dict[str, Any]:
        """Return live agent intelligence state (intent, plan, tools, findings, status) for a task."""
        return await _dispatch("intel.activity_state", {"task_id": task_id})

    @mcp.tool()
    async def get_agent_context_state(task_id: str | None = None) -> dict[str, Any]:
        """Return selected and active/inactive context items for a task."""
        return await _dispatch("intel.context_state", {"task_id": task_id})

    @mcp.tool()
    async def get_agent_execution_plan(task_id: str | None = None) -> dict[str, Any]:
        """Return the user-facing execution plan and step statuses for a task."""
        return await _dispatch("intel.execution_plan", {"task_id": task_id})

    # --- Contextual Knowledge Exploration & Briefing Tools ---

    @mcp.tool()
    async def plan_contextual_knowledge(
        query: str,
        domain: str | None = None,
        session_id: str = "default",
        task_id: str | None = None,
        gather_evidence: bool = False,
        dimensions_override: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Analyze learning intent & domain to create a structured contextual knowledge exploration plan.

        Evaluates universal & domain-specific dimensions (definition, principles, construction, components,
        working mechanism, types, equations, applications, comparisons, relationships, and further exploration),
        resolves prerequisite dependencies, prioritizes via InformationPreferenceEngine, and builds a relationship graph.
        """
        return await _dispatch(
            "knowledge.plan",
            {
                "query": query,
                "domain": domain,
                "session_id": session_id,
                "task_id": task_id,
                "gather_evidence": gather_evidence,
                "dimensions_override": dimensions_override,
                "sources": sources,
            },
        )

    @mcp.tool()
    async def get_knowledge_briefing(
        query_or_plan_id: str,
        domain: str | None = None,
        dimensions_override: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
        custom_panels: list[dict[str, Any]] | None = None,
        project_huds: bool = True,
        layout: Literal["auto", "spatial", "grid", "focus_left", "focus_right", "columns", "rows", "cascade"] = "spatial",
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Generate a 6-layer knowledge briefing and project complementary spatial HUDs onto VISION.

        For broad learning questions, orchestrates distinct non-overlapping HUDs (overview, diagram/architecture,
        knowledge graph, comparison, charts, workflow simulator, timeline, and evidence) instead of a single definition.
        Accepts agent-supplied `dimensions_override`, verified `sources`, or `custom_panels`.
        """
        return await _dispatch(
            "knowledge.briefing",
            {
                "query_or_plan_id": query_or_plan_id,
                "domain": domain,
                "dimensions_override": dimensions_override,
                "sources": sources,
                "custom_panels": custom_panels,
                "project_huds": project_huds,
                "layout": layout,
                "session_id": session_id,
            },
        )

    @mcp.tool()
    async def expand_knowledge_dimension(
        dimension_id: str,
        plan_id: str | None = None,
        level: Literal[1, 2, 3] = 2,
        detail_content: dict[str, Any] | None = None,
        sources: list[dict[str, Any]] | None = None,
        open_hud: bool = True,
    ) -> dict[str, Any]:
        """Expand a knowledge dimension to Level 2 (Detailed) or Level 3 (Advanced) and update/open its HUD."""
        return await _dispatch(
            "knowledge.expand_dimension",
            {
                "plan_id": plan_id,
                "dimension_id": dimension_id,
                "level": level,
                "detail_content": detail_content,
                "sources": sources,
                "open_hud": open_hud,
            },
        )

    @mcp.tool()
    async def explore_related_concept(
        concept: str,
        plan_id: str | None = None,
        node_id: str | None = None,
        relation_label: str = "related_to",
        open_hud: bool = True,
        update_graph: bool = True,
    ) -> dict[str, Any]:
        """Explore a related concept or knowledge graph node while preserving subject context."""
        return await _dispatch(
            "knowledge.explore_concept",
            {
                "plan_id": plan_id,
                "concept": concept,
                "node_id": node_id,
                "relation_label": relation_label,
                "open_hud": open_hud,
                "update_graph": update_graph,
            },
        )

    @mcp.tool()
    async def get_knowledge_coverage(plan_id: str | None = None) -> dict[str, Any]:
        """Return knowledge plan coverage metrics, essential dimension completion, and verification status."""
        return await _dispatch("knowledge.coverage", {"plan_id": plan_id})

    @mcp.tool()
    async def expand_knowledge_cluster(
        cluster_id: str,
        plan_id: str | None = None,
        viz_id: str | None = None,
    ) -> dict[str, Any]:
        """Expand a semantic cluster in the active knowledge graph without expanding unrelated clusters."""
        return await _dispatch(
            "knowledge.graph.expand_cluster",
            {"cluster_id": cluster_id, "plan_id": plan_id, "viz_id": viz_id},
        )

    @mcp.tool()
    async def collapse_knowledge_cluster(
        cluster_id: str,
        plan_id: str | None = None,
        viz_id: str | None = None,
    ) -> dict[str, Any]:
        """Collapse a semantic cluster back to overview density in the active knowledge graph."""
        return await _dispatch(
            "knowledge.graph.collapse_cluster",
            {"cluster_id": cluster_id, "plan_id": plan_id, "viz_id": viz_id},
        )

    @mcp.tool()
    async def focus_knowledge_node(
        node_id: str,
        plan_id: str | None = None,
        viz_id: str | None = None,
        isolate: bool = False,
    ) -> dict[str, Any]:
        """Focus and highlight a node and its relationships in the active knowledge graph."""
        return await _dispatch(
            "knowledge.graph.focus_node",
            {"node_id": node_id, "plan_id": plan_id, "viz_id": viz_id, "isolate": isolate},
        )

    @mcp.tool()
    async def search_knowledge_nodes(
        query: str,
        plan_id: str | None = None,
        viz_id: str | None = None,
    ) -> dict[str, Any]:
        """Search all knowledge graph nodes (including collapsed clusters) and reveal matching paths."""
        return await _dispatch(
            "knowledge.graph.search",
            {"query": query, "plan_id": plan_id, "viz_id": viz_id},
        )

    @mcp.tool()
    async def filter_knowledge_graph(
        plan_id: str | None = None,
        viz_id: str | None = None,
        category: str | None = None,
        layout: Literal["auto", "hierarchical", "radial", "clustered", "cose", "breadthfirst"] | None = None,
        relation_type: str | None = None,
    ) -> dict[str, Any]:
        """Filter the active knowledge graph by category, relation type, or switch its layout mode."""
        return await _dispatch(
            "knowledge.graph.filter",
            {
                "plan_id": plan_id,
                "viz_id": viz_id,
                "category": category,
                "layout": layout,
                "relation_type": relation_type,
            },
        )

    @mcp.tool()
    async def get_knowledge_graph_state(plan_id: str | None = None) -> dict[str, Any]:
        """Inspect total nodes, clusters, expanded state, layout, and focused node of a knowledge graph."""
        return await _dispatch("knowledge.graph.state", {"plan_id": plan_id})

    return mcp
