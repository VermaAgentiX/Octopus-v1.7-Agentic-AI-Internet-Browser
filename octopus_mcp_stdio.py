"""Optional stdio MCP proxy that forwards tool calls to the running Octopus GUI HTTP server.

Usage:
    python octopus_mcp_stdio.py

Configure OCTOPUS_MCP_URL (default: http://127.0.0.1:8765/mcp) if needed.
"""

from __future__ import annotations

import os
from typing import Any, Literal

from fastmcp import Client, FastMCP


OCTOPUS_HTTP_URL = os.environ.get("OCTOPUS_MCP_URL", "http://127.0.0.1:8765/mcp")

proxy = FastMCP(
    name="Octopus Visual Intelligence (Stdio Proxy)",
    instructions=(
        "Forwards MCP tool calls to Octopus J.A.R.V.I.S. Visual Intelligence. "
        "Independently decide when and how to visualize intelligence using `present_visualization` "
        "(for autonomous single- or multi-panel HUD presentations) or specific `show_*` tools, "
        "and reuse `viz_id`s with `update_visualization` instead of creating duplicates."
    ),
)


async def _forward(tool_name: str, arguments: dict[str, Any]) -> Any:
    cleaned = {k: v for k, v in arguments.items() if v is not None}
    async with Client(OCTOPUS_HTTP_URL) as client:
        result = await client.call_tool(tool_name, cleaned)
        if hasattr(result, "structured_content") and result.structured_content is not None:
            return result.structured_content
        if hasattr(result, "data") and result.data is not None:
            return result.data
        return [getattr(item, "text", str(item)) for item in getattr(result, "content", [])]


@proxy.tool()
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
    geometry: dict[str, float | int | str] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
    replace_existing: bool = False,
    update_existing: bool = True,
) -> Any:
    """Autonomously create or update a single or multi-panel spatial J.A.R.V.I.S. HUD presentation."""
    return await _forward("present_visualization", locals())


@proxy.tool()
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
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display a frameless circular J.A.R.V.I.S. holographic scanner."""
    return await _forward("show_circular_scanner", locals())


@proxy.tool()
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
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display a structured holographic information HUD inside Octopus."""
    return await _forward("show_information", locals())


@proxy.tool()
async def show_dashboard(
    title: str,
    kpis: list[dict[str, Any]] | None = None,
    widgets: list[dict[str, Any]] | None = None,
    subtitle: str | None = None,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive dashboard inside Octopus."""
    return await _forward("show_dashboard", locals())


@proxy.tool()
async def show_chart(
    title: str,
    series: list[dict[str, Any]],
    chart_type: Literal["bar", "line", "scatter", "pie", "area", "radar", "heatmap"] = "bar",
    x_label: str | None = None,
    y_label: str | None = None,
    layout_options: dict[str, Any] | None = None,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive Plotly chart inside Octopus."""
    return await _forward("show_chart", locals())


@proxy.tool()
async def show_comparison(
    title: str,
    entities: list[dict[str, Any]],
    criteria: list[dict[str, Any]],
    values: dict[str, dict[str, Any]],
    verdict: str | None = None,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive comparison matrix inside Octopus."""
    return await _forward("show_comparison", locals())


@proxy.tool()
async def show_diagram(
    title: str,
    mermaid_code: str,
    diagram_type: Literal["flowchart", "sequence", "architecture", "class", "state", "er"] = "flowchart",
    caption: str | None = None,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display a Mermaid diagram inside Octopus."""
    return await _forward("show_diagram", locals())


@proxy.tool()
async def show_knowledge_graph(
    title: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    layout: Literal["cose", "breadthfirst", "circle", "grid"] = "cose",
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive Cytoscape knowledge graph inside Octopus."""
    return await _forward("show_knowledge_graph", locals())


@proxy.tool()
async def show_timeline(
    title: str,
    events: list[dict[str, Any]],
    orientation: Literal["vertical", "horizontal"] = "vertical",
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive timeline inside Octopus."""
    return await _forward("show_timeline", locals())


@proxy.tool()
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
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display a Research HUD with verified findings, confidence meter, and sources."""
    return await _forward("show_research", locals())


@proxy.tool()
async def show_code(
    title: str,
    files: list[dict[str, Any]],
    active_file: str | None = None,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display syntax-highlighted code inside Octopus."""
    return await _forward("show_code", locals())


@proxy.tool()
async def show_image_gallery(
    title: str,
    images: list[dict[str, Any]],
    columns: int = 3,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display an interactive image gallery inside Octopus."""
    return await _forward("show_image_gallery", locals())


@proxy.tool()
async def show_webpage(
    title: str,
    url: str,
    zoom: float = 0.85,
    pinned: bool = False,
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Open a webpage inside an Octopus Qt WebEngine window."""
    return await _forward("show_webpage", locals())


@proxy.tool()
async def show_custom_hud(
    title: str,
    html: str,
    css: str = "",
    js: str = "",
    viz_id: str | None = None,
    geometry: dict[str, float | int] | None = None,
    window_mode: Literal["floating", "docked"] | None = None,
) -> Any:
    """Display a sandboxed custom HTML/CSS/JS holographic widget inside Octopus."""
    return await _forward("show_custom_hud", locals())


@proxy.tool()
async def update_visualization(
    viz_id: str,
    payload: dict[str, Any] | None = None,
    mode: Literal["merge", "append", "replace"] = "merge",
    title: str | None = None,
    geometry: dict[str, float | int | str] | None = None,
    focus: bool = True,
    collapsed: bool | None = None,
    pinned: bool | None = None,
    visible: bool | None = None,
    click_through: bool | None = None,
) -> Any:
    """Update an active visualization window by viz_id."""
    return await _forward("update_visualization", locals())


@proxy.tool()
async def close_visualization(
    viz_id: str | None = None,
    close_all: bool = False,
) -> Any:
    """Close one or all visualization windows."""
    return await _forward("close_visualization", locals())


@proxy.tool()
async def close_all_visualizations() -> Any:
    """Close every active visualization HUD window."""
    return await _forward("close_all_visualizations", {})


@proxy.tool()
async def list_visualizations(include_payloads: bool = False) -> Any:
    """List all active visualization HUD windows."""
    return await _forward("list_visualizations", locals())


@proxy.tool()
async def get_visualization_status(
    viz_id: str,
    include_payload: bool = False,
) -> Any:
    """Get detailed state and geometry for a single visualization."""
    return await _forward("get_visualization_status", locals())


@proxy.tool()
async def arrange_workspace(
    layout: Literal["grid", "focus_left", "focus_right", "columns", "rows", "cascade"] = "grid",
    placements: list[dict[str, Any]] | None = None,
    include_browsers: bool = True,
) -> Any:
    """Arrange or tile open visualizations and browsers cleanly on the user's screen."""
    return await _forward("arrange_workspace", locals())


@proxy.tool()
async def get_application_status(include_payloads: bool = False) -> Any:
    """Retrieve active visualization IDs and Octopus status."""
    return await _forward("get_application_status", locals())


@proxy.tool()
async def get_octopus_status(include_payloads: bool = False) -> Any:
    """Retrieve full Octopus J.A.R.V.I.S. platform status."""
    return await _forward("get_octopus_status", locals())


@proxy.tool()
async def get_active_windows() -> Any:
    """Return active HUD visualization windows and classic browser windows."""
    return await _forward("get_active_windows", {})


@proxy.tool()
async def get_agent_connection_status() -> Any:
    """Retrieve FastMCP server status and last agent call telemetry."""
    return await _forward("get_agent_connection_status", {})


@proxy.tool()
async def get_system_information() -> Any:
    """Retrieve host OS, CPU, RAM, display bounds, and HUD settings."""
    return await _forward("get_system_information", {})


@proxy.tool()
async def notify_user(
    message: str,
    title: str = "OCTOPUS // J.A.R.V.I.S.",
    level: Literal["info", "success", "warning", "error"] = "info",
    duration_ms: int = 4500,
) -> Any:
    """Display an animated holographic J.A.R.V.I.S. toast notification."""
    return await _forward("notify_user", locals())


@proxy.tool()
async def report_task_start(
    user_request: str,
    plan_summary: str = "",
    task_id: str | None = None,
    show_hud: bool = False,
    announce: bool = True,
    language: Literal["auto", "en", "hi"] = "auto",
) -> Any:
    """Initialize J.A.R.V.I.S. task context and speak a short acknowledgment."""
    return await _forward("report_task_start", locals())


@proxy.tool()
async def report_task_progress(
    action: str,
    result: str | None = None,
    hud_title: str | None = None,
    viz_type: str | None = None,
    success: bool = True,
    important: bool = False,
    announce: bool = True,
) -> Any:
    """Record a real task progress step and optionally speak a concise context-aware update."""
    return await _forward("report_task_progress", locals())


@proxy.tool()
async def announce_task_summary(
    user_request: str = "",
    final_response: str = "",
    important_results: list[str] | None = None,
    completed_actions: list[str] | None = None,
    failed_actions: list[str] | None = None,
    task_status: Literal["completed", "partial", "failed"] = "completed",
    spoken_summary: str | None = None,
    language: Literal["auto", "en", "hi"] = "auto",
) -> Any:
    """Speak an intelligent 10-25s J.A.R.V.I.S. summary after the final HUD appears."""
    return await _forward("announce_task_summary", locals())


@proxy.tool()
async def speak_update(
    message: str,
    priority: Literal["low", "medium", "high", "final"] = "medium",
    language: Literal["auto", "en", "hi"] = "auto",
) -> Any:
    """Queue a spoken J.A.R.V.I.S. voice update with priority."""
    return await _forward("speak_update", locals())


@proxy.tool()
async def stop_voice() -> Any:
    """Immediately stop active J.A.R.V.I.S. speech and clear the voice queue."""
    return await _forward("stop_voice", {})


@proxy.tool()
async def get_voice_status() -> Any:
    """Return J.A.R.V.I.S. voice settings, speaking state, and queue depth."""
    return await _forward("get_voice_status", {})


@proxy.tool()
async def evaluate_visual_context(
    user_request: str,
    target_id: str = "*",
    entities: list[str] | None = None,
    search_results: list[dict[str, Any]] | None = None,
    page_urls: list[str] | None = None,
    final_response: str = "",
) -> Any:
    """Evaluate visual relevance and load verified contextual images into Octopus HUDs."""
    return await _forward("evaluate_visual_context", locals())


@proxy.tool()
async def get_visual_status() -> Any:
    """Return intelligent visual engine settings and image cache statistics."""
    return await _forward("get_visual_status", {})


@proxy.tool()
async def get_pending_user_requests(clear: bool = True) -> Any:
    """Fetch user questions typed into the Octopus bottom Commander searchbar for MCP agents."""
    return await _forward("get_pending_user_requests", locals())


@proxy.tool()
async def ask_octopus_agent(query: str) -> Any:
    """Submit a user query to Octopus's configured AI Agent Orchestrator (Gemini/OpenAI/Ollama/MCP)."""
    return await _forward("ask_octopus_agent", locals())


if __name__ == "__main__":
    proxy.run(transport="stdio")
