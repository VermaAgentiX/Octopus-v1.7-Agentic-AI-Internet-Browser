"""Pydantic v2 data contracts for Octopus visualizations, commands, and status."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from octopus.config import ALLOWED_WEB_SCHEMES


VizType = Literal[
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

WindowMode = Literal["floating", "docked"]
PatchMode = Literal["merge", "append", "replace"]
SpatialZone = Literal[
    "auto",
    "center",
    "left",
    "right",
    "top_left",
    "top_center",
    "top_right",
    "bottom",
    "bottom_left",
    "bottom_right",
]


def _validate_http_url(value: str) -> str:
    """Ensure external URLs use only http or https schemes."""
    from urllib.parse import urlparse

    parsed = urlparse(value.strip())
    if parsed.scheme.lower() not in ALLOWED_WEB_SCHEMES or not parsed.netloc:
        raise ValueError(f"URL must use http or https with a valid host: {value!r}")
    return value.strip()


class WindowGeometry(BaseModel):
    """Window position and dimensions (supports pixels, 0.0-1.0 ratios, or spatial zones)."""

    model_config = ConfigDict(extra="forbid")

    x: int | None = None
    y: int | None = None
    width: int = Field(default=520, ge=240, le=3840)
    height: int = Field(default=420, ge=160, le=2160)
    x_pct: float | None = Field(default=None, ge=0.0, le=1.0)
    y_pct: float | None = Field(default=None, ge=0.0, le=1.0)
    w_pct: float | None = Field(default=None, gt=0.05, le=1.0)
    h_pct: float | None = Field(default=None, gt=0.05, le=1.0)
    zone: SpatialZone | None = None


class InfoSection(BaseModel):
    model_config = ConfigDict(extra="allow")
    heading: str
    body_markdown: str = ""
    bullets: list[str] = Field(default_factory=list)


class FactItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    value: str


class SourceLink(BaseModel):
    model_config = ConfigDict(extra="allow")
    title: str
    url: str

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        return _validate_http_url(v)


class InformationPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    summary: str = ""
    sections: list[InfoSection] = Field(default_factory=list)
    facts: list[FactItem] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _coerce_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        content = out.get("content")
        if isinstance(content, dict):
            if not out.get("summary"):
                out["summary"] = str(
                    content.get("summary")
                    or content.get("overview")
                    or content.get("description")
                    or ""
                )
            key_points = content.get("key_points")
            if isinstance(key_points, list) and not out.get("sections"):
                out["sections"] = [
                    {"heading": "Key Points", "bullets": [str(x) for x in key_points]}
                ]
            for fld in ("sections", "facts", "sources", "tags"):
                if not out.get(fld) and isinstance(content.get(fld), list):
                    out[fld] = content[fld]
        if not out.get("summary") and out.get("overview"):
            out["summary"] = str(out["overview"])
        return out


class KpiItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    value: str | int | float
    delta: str | None = None
    trend: Literal["up", "down", "neutral"] | None = None


class DashboardWidget(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    title: str = ""
    kind: Literal["chart", "table", "markdown", "metrics", "status", "progress"]
    span: int = Field(default=6, ge=1, le=12)
    config: dict[str, Any] = Field(default_factory=dict)


class DashboardPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    subtitle: str | None = None
    kpis: list[KpiItem] = Field(default_factory=list)
    widgets: list[DashboardWidget] = Field(default_factory=list)


class ChartSeries(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    x: list[Any] = Field(default_factory=list)
    y: list[Any] = Field(default_factory=list)
    type: str | None = None


class ChartPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    chart_type: Literal["bar", "line", "scatter", "pie", "area", "radar", "heatmap"] = "bar"
    x_label: str | None = None
    y_label: str | None = None
    series: list[ChartSeries] = Field(default_factory=list)
    layout_options: dict[str, Any] = Field(default_factory=dict)


class ComparisonEntity(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    badge: str | None = None
    subtitle: str | None = None


class ComparisonCriterion(BaseModel):
    model_config = ConfigDict(extra="allow")
    key: str
    label: str
    unit: str | None = None
    higher_is_better: bool | None = None


class ComparisonPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    entities: list[ComparisonEntity] = Field(default_factory=list)
    criteria: list[ComparisonCriterion] = Field(default_factory=list)
    values: dict[str, dict[str, Any]] = Field(default_factory=dict)
    verdict: str | None = None


class DiagramPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    diagram_type: Literal["flowchart", "sequence", "architecture", "class", "state", "er"] = "flowchart"
    mermaid_code: str
    caption: str | None = None


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    group: str | None = None
    description: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _coerce_label(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("label"):
            out["label"] = str(out.get("name") or out.get("title") or out.get("id") or "Node")
        return out


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="allow")
    source: str
    target: str
    label: str | None = None
    weight: float | None = None


class KnowledgeGraphPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    layout: Literal["cose", "breadthfirst", "circle", "grid"] = "cose"


class TimelineEvent(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    date: str
    title: str
    summary: str = ""
    category: str | None = None
    details: str | None = None
    media_url: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_timeline_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("date"):
            out["date"] = str(
                out.get("year") or out.get("timestamp") or out.get("time") or "TBD"
            )
        if not out.get("id"):
            slug = str(out.get("title") or out["date"]).lower().replace(" ", "-")[:24]
            out["id"] = f"ev-{slug}"
        return out

    @field_validator("media_url")
    @classmethod
    def check_media_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_http_url(v)


class TimelinePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    events: list[TimelineEvent] = Field(default_factory=list)
    orientation: Literal["vertical", "horizontal"] = "vertical"


class CodeFileItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    filename: str
    language: str = "plaintext"
    code: str
    highlights: list[int] = Field(default_factory=list)
    notes: str | None = None


class CodePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    files: list[CodeFileItem] = Field(default_factory=list)
    active_file: str | None = None


class GalleryImageItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str
    title: str | None = None
    caption: str | None = None
    source_url: str | None = None

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        return _validate_http_url(v)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_http_url(v)


class ImageGalleryPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    images: list[GalleryImageItem] = Field(default_factory=list)
    columns: int = Field(default=3, ge=1, le=6)


class WebpagePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str
    zoom: float = Field(default=0.85, ge=0.25, le=3.0)
    pinned: bool = False

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        return _validate_http_url(v)


class ResearchResultItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    title: str
    url: str
    snippet: str = ""
    source: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    verified: bool | None = None

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        return _validate_http_url(v)


class ResearchFindingItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    claim: str
    status: Literal["verified", "probable", "unverified", "disputed"] = "verified"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence: str | None = None


class ResearchPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    query: str = ""
    summary: str = ""
    findings: list[ResearchFindingItem] = Field(default_factory=list)
    results: list[ResearchResultItem] = Field(default_factory=list)
    related_topics: list[str] = Field(default_factory=list)
    overall_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class CustomHudPayload(BaseModel):
    """Sandboxed agent-authored HTML/CSS/JS visualization payload."""

    model_config = ConfigDict(extra="allow")
    html: str = Field(..., min_length=1, max_length=200_000)
    css: str = Field(default="", max_length=80_000)
    js: str = Field(default="", max_length=80_000)
    sandboxed: bool = True

    @field_validator("html", "css", "js")
    @classmethod
    def _reject_bridge_and_external_script(cls, v: str) -> str:
        lowered = v.lower()
        forbidden = (
            "qwebchannel",
            "octopusbridge",
            "window.parent",
            "window.top",
            "top.location",
            "parent.location",
            "file://",
        )
        for token in forbidden:
            if token in lowered:
                raise ValueError(f"Forbidden token in custom HUD payload: {token!r}")
        return v


class NotificationPayload(BaseModel):
    title: str = "OCTOPUS // J.A.R.V.I.S."
    message: str
    level: Literal["info", "success", "warning", "error"] = "info"
    duration_ms: int = Field(default=4500, ge=1000, le=20000)


class CircularScannerMetric(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    value: str | int | float = ""
    unit: str = ""
    percent: float | None = Field(default=None, ge=0.0, le=100.0)
    status: Literal["nominal", "active", "warning", "critical"] = "nominal"


class CircularScannerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    core_title: str = "SYSTEM"
    core_value: str | int | float = "ONLINE"
    core_subtitle: str = ""
    status: str = "SCANNING"
    scan_mode: Literal["radar", "orbit", "rings", "telemetry"] = "orbit"
    metrics: list[CircularScannerMetric] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    auto_close_ms: int | None = Field(default=None, ge=500, le=60000)


class HudSettings(BaseModel):
    theme: str = "jarvis_hud"
    glass_opacity: float = Field(default=0.58, ge=0.15, le=1.0)
    animations_enabled: bool = True
    scanlines_enabled: bool = True
    particles_enabled: bool = True
    always_on_top_default: bool = True
    low_gpu_mode: bool = False


class VoiceSettings(BaseModel):
    """Persistent configuration for JARVIS Edge TTS voice intelligence."""

    enabled: bool = True
    muted: bool = False
    voice: str = "en-US-GuyNeural"
    hindi_voice: str = "hi-IN-MadhurNeural"
    auto_detect_language: bool = True
    rate: str = "-5%"
    pitch: str = "-2Hz"
    volume: float = Field(default=0.85, ge=0.0, le=1.0)
    announce_progress: bool = True
    announce_final_summary: bool = True
    user_name: str = ""


class VisualSettings(BaseModel):
    """Persistent configuration for Octopus intelligent visual HUD rendering."""

    enabled: bool = True
    max_images: int = Field(default=3, ge=1, le=8)
    auto_load: bool = True
    gallery_layout: Literal["horizontal", "grid"] = "horizontal"
    cache_size_mb: int = Field(default=64, ge=8, le=512)
    timeout_sec: float = Field(default=8.0, ge=2.0, le=30.0)
    show_attribution: bool = True


class AgentSettings(BaseModel):
    """Persistent configuration for direct LLM & MCP agent queries from the searchbar."""

    provider: Literal["auto", "gemini", "openai", "antigravity", "ollama", "mcp_only"] = "auto"
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    auto_project_hud: bool = True
    auto_speak_reply: bool = True
    show_startup_hud: bool = True
    show_system_hud: bool = True


PresentationMode = Literal["focus", "balanced", "developer"]


class InformationPreferences(BaseModel):
    """User-controlled preferences governing what agent intelligence and HUDs appear."""

    presentation_mode: PresentationMode = "balanced"
    show_intent: bool = True
    show_execution_plan: bool = True
    show_context: bool = True
    show_tool_activity: bool = True
    show_tool_inputs: bool = False
    show_tool_outputs: bool = False
    show_findings: bool = True
    show_sources: bool = True
    show_performance_metrics: bool = False
    show_terminal_logs: bool = False
    auto_show_final_results: bool = True
    auto_open_huds: bool = True
    auto_arrange_spatial: bool = True
    animations_enabled: bool = True
    compact_mode: bool = False

    @classmethod
    def for_mode(cls, mode: PresentationMode, **overrides: Any) -> "InformationPreferences":
        """Build a clean preset for 'focus', 'balanced', or 'developer' mode."""
        presets: dict[str, dict[str, Any]] = {
            "focus": {
                "presentation_mode": "focus",
                "show_intent": False,
                "show_execution_plan": False,
                "show_context": False,
                "show_tool_activity": False,
                "show_tool_inputs": False,
                "show_tool_outputs": False,
                "show_findings": True,
                "show_sources": True,
                "show_performance_metrics": False,
                "show_terminal_logs": False,
                "auto_show_final_results": True,
                "auto_open_huds": True,
                "auto_arrange_spatial": True,
                "animations_enabled": True,
                "compact_mode": True,
            },
            "balanced": {
                "presentation_mode": "balanced",
                "show_intent": True,
                "show_execution_plan": True,
                "show_context": True,
                "show_tool_activity": True,
                "show_tool_inputs": False,
                "show_tool_outputs": False,
                "show_findings": True,
                "show_sources": True,
                "show_performance_metrics": False,
                "show_terminal_logs": False,
                "auto_show_final_results": True,
                "auto_open_huds": True,
                "auto_arrange_spatial": True,
                "animations_enabled": True,
                "compact_mode": False,
            },
            "developer": {
                "presentation_mode": "developer",
                "show_intent": True,
                "show_execution_plan": True,
                "show_context": True,
                "show_tool_activity": True,
                "show_tool_inputs": True,
                "show_tool_outputs": True,
                "show_findings": True,
                "show_sources": True,
                "show_performance_metrics": True,
                "show_terminal_logs": True,
                "auto_show_final_results": True,
                "auto_open_huds": True,
                "auto_arrange_spatial": True,
                "animations_enabled": True,
                "compact_mode": False,
            },
        }
        data = dict(presets.get(mode, presets["balanced"]))
        data.update(overrides)
        return cls.model_validate(data)


class StatusIndicatorItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    state: Literal["online", "active", "idle", "warning", "error", "complete"] = "active"
    detail: str = ""


class ProgressIndicatorItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    value: float = Field(default=0.0, ge=0.0, le=100.0)
    status: str = ""


class PresentationPanelSpec(BaseModel):
    """Single panel inside an autonomous agent presentation request."""

    model_config = ConfigDict(extra="allow")
    viz_id: str | None = None
    viz_type: VizType
    title: str
    content: dict[str, Any] = Field(default_factory=dict)
    components: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)
    interactions: dict[str, Any] = Field(default_factory=dict)
    geometry: WindowGeometry | None = None
    window_mode: WindowMode | None = None
    zone: SpatialZone | None = None
    emphasis: Literal["primary", "secondary", "compact"] = "secondary"


class PresentVisualizationRequest(BaseModel):
    """High-level autonomous presentation contract supporting 1 or multiple HUD panels."""

    model_config = ConfigDict(extra="allow")
    title: str
    plan_summary: str | None = None
    viz_type: VizType | None = None
    content: dict[str, Any] | None = None
    panels: list[PresentationPanelSpec] = Field(default_factory=list)
    layout: Literal["auto", "spatial", "grid", "focus_left", "focus_right", "columns", "rows", "cascade"] = "auto"
    components: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)
    interactions: dict[str, Any] = Field(default_factory=dict)
    viz_id: str | None = None
    geometry: WindowGeometry | None = None
    window_mode: WindowMode | None = None
    replace_existing: bool = False
    update_existing: bool = True

    @model_validator(mode="after")
    def _ensure_panels_or_single(self) -> "PresentVisualizationRequest":
        if not self.panels and self.viz_type is None:
            raise ValueError("Provide either 'panels' or 'viz_type' + 'content'.")
        return self


_VIZ_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "information": InformationPayload,
    "circular_scanner": CircularScannerPayload,
    "dashboard": DashboardPayload,
    "chart": ChartPayload,
    "comparison": ComparisonPayload,
    "diagram": DiagramPayload,
    "knowledge_graph": KnowledgeGraphPayload,
    "timeline": TimelinePayload,
    "research": ResearchPayload,
    "code": CodePayload,
    "image_gallery": ImageGalleryPayload,
    "webpage": WebpagePayload,
    "custom_hud": CustomHudPayload,
}


def validate_viz_payload(
    viz_type: VizType,
    raw_content: dict[str, Any],
    *,
    extra_sources: list[SourceLink] | None = None,
    extra_components: list[dict[str, Any]] | None = None,
    interactions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize and validate structured presentation content against the target VizType schema."""
    merged = dict(raw_content or {})

    if extra_sources:
        source_dicts = [s.model_dump() for s in extra_sources]
        if viz_type == "information" and not merged.get("sources"):
            merged["sources"] = source_dicts
        elif viz_type == "research" and not merged.get("results"):
            merged["results"] = [
                {"title": s["title"], "url": s["url"], "verified": True} for s in source_dicts
            ]

    if extra_components:
        statuses: list[dict[str, Any]] = list(merged.get("status_indicators") or [])
        progresses: list[dict[str, Any]] = list(merged.get("progress_indicators") or [])
        widgets: list[dict[str, Any]] = list(merged.get("widgets") or [])
        for idx, comp in enumerate(extra_components):
            kind = str(comp.get("kind") or comp.get("type") or "").lower()
            if kind == "status":
                statuses.append(comp)
            elif kind == "progress":
                progresses.append(comp)
            elif viz_type == "dashboard":
                widgets.append(
                    {
                        "id": comp.get("id") or f"comp-{idx}",
                        "title": comp.get("title") or "",
                        "kind": kind if kind in {"chart", "table", "markdown", "metrics", "status", "progress"} else "markdown",
                        "span": comp.get("span", 6),
                        "config": comp.get("config") or comp,
                    }
                )
        if statuses:
            merged["status_indicators"] = statuses
        if progresses:
            merged["progress_indicators"] = progresses
        if viz_type == "dashboard" and widgets:
            merged["widgets"] = widgets

    if interactions and "pinned" in interactions and "pinned" not in merged:
        merged["pinned"] = bool(interactions["pinned"])

    model_cls = _VIZ_PAYLOAD_MODELS[viz_type]
    validated = model_cls.model_validate(merged)
    return validated.model_dump()


class VisualizationRecord(BaseModel):
    """Serializable metadata + payload snapshot for a persistent visualization."""

    viz_id: str
    viz_type: VizType
    title: str
    window_mode: WindowMode
    geometry: WindowGeometry
    auto_placed: bool = True
    pinned: bool = False
    click_through: bool = False
    version: int = 1
    created_at: str
    updated_at: str
    payload: dict[str, Any] = Field(default_factory=dict)


class VisualizationResult(BaseModel):
    """Standard return contract for visualization MCP tools."""

    ok: bool
    viz_id: str
    viz_type: VizType
    title: str
    version: int
    window_mode: WindowMode
    geometry: WindowGeometry
    message: str | None = None


class ClassicBrowserInfo(BaseModel):
    index: int
    title: str
    url: str
    frozen: bool


class ApplicationStatusResult(BaseModel):
    """Standard return contract for get_application_status."""

    ok: bool = True
    window_mode: WindowMode
    screen_width: int
    screen_height: int
    available_bounds: dict[str, int] = Field(default_factory=dict)
    mcp_url: str
    web_assets_url: str
    classic_browsers: list[ClassicBrowserInfo] = Field(default_factory=list)
    visualizations: list[dict[str, Any]] = Field(default_factory=list)
