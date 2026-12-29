"""FastMCP tool definitions for Octopus Agentic Visual Intelligence Platform."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastmcp import FastMCP

from octopus.bridge.qt_bridge import GuiCommandBridge
from octopus.core.agent_intelligence import (
    AgentEventEnvelope,
    FindingVerificationState,
    PlanStepStatus,
    ToolCallStatus,
)
from octopus.core.models import (
    ChartPayload,
    CircularScannerPayload,
    CodePayload,
    ComparisonPayload,
    CustomHudPayload,
    DashboardPayload,
    DiagramPayload,
    ImageGalleryPayload,
    InformationPayload,
    KnowledgeGraphPayload,
    NotificationPayload,
    PatchMode,
    PresentVisualizationRequest,
    ResearchPayload,
    TimelinePayload,
    WebpagePayload,
    WindowGeometry,
    WindowMode,
)


AUTONOMOUS_AGENT_INSTRUCTIONS = (
    "Octopus is a model-independent J.A.R.V.I.S.-style Spatial Holographic Visual Intelligence Platform. "
    "YOU (the AI agent) autonomously decide HOW many HUDs and WHICH visual perspectives to project—do NOT ask the user.\n\n"
    "AUTONOMOUS MULTI-PERSPECTIVE PRESENTATION STRATEGY:\n"
    "1. Scale HUD count to topic depth: Return plain text for trivial greetings; use 1-2 compact HUDs for simple facts; "
    "use 6-9+ distinct spatial HUD projections when explaining rich systems, physics, architectures, or deep research "
    "(covering animated simulations, telemetry rings, engineering briefs, comparison matrices, component diagrams, "
    "knowledge graphs, characteristic charts, timelines, and verified sources simultaneously).\n"
    "2. Think spatially across all 9 peripheral & central zones: ('center', 'top_center', 'top_left', 'top_right', "
    "'left', 'right', 'bottom_left', 'bottom', 'bottom_right', or 'auto') so projections surround the user without colliding.\n"
    "3. Prefer `present_visualization` with `layout='spatial'` and rich animated `custom_hud` / `circular_scanner` / "
    "`knowledge_graph` / `diagram` / `chart` / `comparison` / `timeline` / `research` / `information` panels.\n"
    "4. Reuse semantic `viz_id`s with `update_visualization` or `present_visualization` when updating an active topic.\n"
    "5. VOICE SYNCHRONIZATION (J.A.R.V.I.S.): Octopus speaks context-aware updates synchronized with its HUDs. "
    "Call `report_task_start` when starting a multi-step task, `report_task_progress` for key milestones, and "
    "`announce_task_summary` after projecting final HUDs to deliver a crisp 10-25s spoken summary. "
    "When the user asks in Hindi or Hinglish, write `spoken_summary` / `speech_summary` in natural Hindi (Devanagari) "
    "or pass `language='hi'` so Octopus automatically speaks with its natural Hindi neural voice.\n"
    "6. REAL-TIME AGENT INTELLIGENCE REPORTING: At task start, call `publish_agent_intent`, `publish_execution_plan`, "
    "and `publish_context_selected`. During execution, report real plan changes, context updates, actual MCP tool runs "
    "(`publish_tool_activity` with matching `call_id` on start & completion), and evidence-backed findings "
    "(`publish_agent_finding`). On completion, call `publish_agent_completion`. Never invent progress, never claim a tool "
    "ran unless it actually ran, never mark a finding VERIFIED without evidence/source, and never expose private reasoning."
)


def create_mcp_server(
    bridge: GuiCommandBridge,
    command_timeout: float = 15.0,
) -> FastMCP:
    """Create and configure the FastMCP server bound to the GUI command bridge."""

    mcp = FastMCP(
        name="Octopus Visual Intelligence",
        instructions=AUTONOMOUS_AGENT_INSTRUCTIONS,
    )

    async def _dispatch(action: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await bridge.dispatch_async(action, payload, timeout=command_timeout)

    @mcp.resource("octopus://presentation-capabilities")
    def get_presentation_capabilities() -> str:
        """Describe available J.A.R.V.I.S. HUD visualization types, layouts, and component schemas."""
        return json.dumps(
            {
                "primary_orchestrator": "present_visualization",
                "viz_types": [
                    "information",
                    "circular_scanner",
                    "comparison",
                    "chart",
                    "knowledge_graph",
                    "diagram",
                    "timeline",
                    "research",
                    "dashboard",
                    "image_gallery",
                    "code",
                    "webpage",
                    "custom_hud",
                ],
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
        """Generate an autonomous J.A.R.V.I.S. presentation planning prompt for any external agent."""
        focus = f"User query: {user_query}\n\n" if user_query else ""
        return (
            f"{focus}{AUTONOMOUS_AGENT_INSTRUCTIONS}\n\n"
            "Before calling `present_visualization`, draft a concise `plan_summary` explaining "
            "why each selected HUD panel improves comprehension."
        )

    @mcp.tool()
    async def present_visualization(
        title: str,
        viz_type: Literal[
            "information",
            "circular_scanner",
            "dashboard",
            "chart",
            "comparison",
            "diagram",
            "knowledge_graph",
            "timeline",
            "research",
            "code",
            "image_gallery",
            "webpage",
            "custom_hud",
        ]
        | None = None,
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
        layout: Literal["cose", "breadthfirst", "circle", "grid"] = "cose",
        viz_id: str | None = None,
        geometry: dict[str, float | int] | None = None,
        window_mode: WindowMode | None = None,
    ) -> dict[str, Any]:
        """Render an interactive node-link knowledge graph or network topology using Cytoscape.js."""
        validated = KnowledgeGraphPayload(
            nodes=nodes,
            edges=edges,
            layout=layout,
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
        """Open a live webpage inside an Octopus Qt WebEngine window."""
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
        """Return Octopus application state, active visualization IDs, geometries, and classic browsers."""
        return await _dispatch("app.status", {"include_payloads": include_payloads})

    @mcp.tool()
    async def get_octopus_status(include_payloads: bool = False) -> dict[str, Any]:
        """Return full Octopus J.A.R.V.I.S. platform status, active HUDs, and browser state."""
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
        """Return FastMCP server status, active uplink URL, call counters, and last tool timestamp."""
        return await _dispatch("app.agent_status", {})

    @mcp.tool()
    async def get_system_information() -> dict[str, Any]:
        """Return host OS, CPU cores, memory load, display bounds, and active HUD settings."""
        return await _dispatch("app.system_info", {})

    @mcp.tool()
    async def notify_user(
        message: str,
        title: str = "OCTOPUS // J.A.R.V.I.S.",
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
        """Fetch user questions typed into the Octopus bottom Commander searchbar for MCP agents."""
        return await _dispatch("agent.pending_requests", {"clear": clear})

    @mcp.tool()
    async def ask_octopus_agent(query: str) -> dict[str, Any]:
        """Submit a user query to Octopus's configured AI Agent Orchestrator (Gemini/OpenAI/Ollama/MCP)."""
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
        mcp_server: str = "octopus",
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

    return mcp
