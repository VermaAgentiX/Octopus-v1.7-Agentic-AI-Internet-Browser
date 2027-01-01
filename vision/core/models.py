"""Pydantic v2 data contracts for VISION visualizations, commands, and status."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vision.config import ALLOWED_WEB_SCHEMES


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
    # A. Agent Intelligence Visualizations
    "agent_intent",
    "execution_plan",
    "agent_activity",
    "context_explorer",
    "agent_neural_graph",
    "terminal",
    "agent_performance",
    # B. Developer and Software Engineering Visualizations
    "api_explorer",
    "database_explorer",
    "file_explorer",
    "code_diff",
    "debugger",
    "architecture_map",
    "network_monitor",
    # C. Data and Information Visualizations
    "data_table",
    "geospatial_map",
    "workflow_simulator",
    "document_viewer",
    "media_inspector",
    "decision_matrix",
]

ALL_VIZ_TYPES: tuple[str, ...] = (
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
    "agent_intent",
    "execution_plan",
    "agent_activity",
    "context_explorer",
    "agent_neural_graph",
    "terminal",
    "agent_performance",
    "api_explorer",
    "database_explorer",
    "file_explorer",
    "code_diff",
    "debugger",
    "architecture_map",
    "network_monitor",
    "data_table",
    "geospatial_map",
    "workflow_simulator",
    "document_viewer",
    "media_inspector",
    "decision_matrix",
)

DensityState = Literal["compact", "expanded", "maximized"]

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
    width: int = Field(default=520, ge=140, le=3840)
    height: int = Field(default=420, ge=110, le=2160)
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
    source_url: str | None = None
    source_name: str | None = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


class FactItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    label: str
    value: str
    source_url: str | None = None
    source_name: str | None = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


class SourceLink(BaseModel):
    model_config = ConfigDict(extra="allow")
    source_id: str | None = None
    title: str
    url: str
    source: str | None = None
    snippet: str = ""
    credibility: Literal["official", "encyclopedia", "news", "web"] = "web"
    verified: bool = False
    retrieved_at: str | None = None
    claim_ref: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_source_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("source_id") and out.get("id"):
            out["source_id"] = str(out["id"])
        if not out.get("url") and out.get("source_url"):
            out["url"] = str(out["source_url"])
        if not out.get("source") and out.get("source_name"):
            out["source"] = str(out["source_name"])
        if not out.get("snippet") and out.get("excerpt"):
            out["snippet"] = str(out["excerpt"])
        url = str(out.get("url") or "").strip()
        if not out.get("source") and url:
            from urllib.parse import urlparse

            host = urlparse(url).netloc.replace("www.", "")
            if host:
                out["source"] = host
        if not out.get("title"):
            out["title"] = str(out.get("source") or url or "Source")
        cred = str(out.get("credibility") or "web").lower()
        if cred not in {"official", "encyclopedia", "news", "web"}:
            cred = "web"
        out["credibility"] = cred
        return out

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
    sources: list[SourceLink] = Field(default_factory=list)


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
    sources: list[SourceLink] = Field(default_factory=list)


class ComparisonEntity(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    badge: str | None = None
    subtitle: str | None = None
    source_url: str | None = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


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
    sources: list[SourceLink] = Field(default_factory=list)


class DiagramPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    diagram_type: Literal["flowchart", "sequence", "architecture", "class", "state", "er"] = "flowchart"
    mermaid_code: str
    caption: str | None = None
    sources: list[SourceLink] = Field(default_factory=list)


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    group: str | None = None
    category: str | None = None
    description: str | None = None
    importance: int = Field(default=3, ge=1, le=5)
    parent_id: str | None = None
    cluster_id: str | None = None
    level: int = Field(default=1, ge=1, le=3)
    expanded: bool | None = None
    dimension_id: str | None = None
    source_url: str | None = None
    source_name: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)

    @model_validator(mode="before")
    @classmethod
    def _coerce_label(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("label"):
            out["label"] = str(out.get("name") or out.get("title") or out.get("id") or "Node")
        if not out.get("group") and out.get("category"):
            out["group"] = str(out["category"])
        if not out.get("category") and out.get("group"):
            out["category"] = str(out["group"])
        return out


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="allow")
    source: str
    target: str
    label: str | None = None
    relation_type: str | None = None
    directed: bool = True
    weight: float | None = None


class KnowledgeGraphPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    layout: Literal[
        "auto",
        "hierarchical",
        "radial",
        "clustered",
        "cose",
        "breadthfirst",
        "circle",
        "grid",
    ] = "auto"
    density_mode: Literal["auto", "overview", "clustered", "full"] = "auto"
    initial_expanded_clusters: list[str] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    date: str
    title: str
    summary: str = ""
    category: str | None = None
    details: str | None = None
    media_url: str | None = None
    source_url: str | None = None
    source_name: str | None = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)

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
    sources: list[SourceLink] = Field(default_factory=list)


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
    sources: list[SourceLink] = Field(default_factory=list)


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
    sources: list[SourceLink] = Field(default_factory=list)


class WebpagePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str
    zoom: float = Field(default=0.85, ge=0.25, le=3.0)
    pinned: bool = False
    originating_hud_id: str | None = None
    originating_hud_title: str | None = None
    research_session_id: str | None = None
    source_id: str | None = None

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
    credibility: Literal["official", "encyclopedia", "news", "web"] = "web"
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
    source_url: str | None = None
    source_name: str | None = None

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


class ResearchPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    query: str = ""
    summary: str = ""
    findings: list[ResearchFindingItem] = Field(default_factory=list)
    results: list[ResearchResultItem] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)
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
            "visionbridge",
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
    title: str = "VISION // J.A.R.V.I.S."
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
    """Persistent configuration for JARVIS multi-engine human-like voice intelligence."""

    tts_provider: Literal["auto", "edge", "gemini", "openai", "sarvam", "elevenlabs", "kokoro"] = "auto"
    tts_api_key: str = ""
    studio_voice: str = ""
    enabled: bool = True
    muted: bool = False
    voice: str = "en-US-AndrewNeural"
    hindi_voice: str = "hi-IN-SwaraNeural"
    auto_detect_language: bool = True
    rate: str = "+0%"
    pitch: str = "+0Hz"
    volume: float = Field(default=0.85, ge=0.0, le=1.0)
    announce_progress: bool = True
    announce_final_summary: bool = True
    user_name: str = ""


class VisualSettings(BaseModel):
    """Persistent configuration for VISION intelligent visual HUD rendering."""

    enabled: bool = True
    max_images: int = Field(default=7, ge=1, le=10)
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
    antigravity_model: str = ""
    antigravity_conversation_id: str = ""
    antigravity_timeout_sec: int = Field(default=300, ge=15, le=1800)
    base_url: str = ""
    auto_project_hud: bool = True
    auto_speak_reply: bool = True
    show_startup_hud: bool = True
    show_system_hud: bool = True


PresentationMode = Literal["focus", "balanced", "developer"]


class InformationPreferences(BaseModel):
    """User-controlled preferences governing what agent intelligence and HUDs appear."""

    presentation_mode: PresentationMode = "developer"
    show_intent: bool = True
    show_execution_plan: bool = True
    show_context: bool = True
    show_tool_activity: bool = True
    show_tool_inputs: bool = True
    show_tool_outputs: bool = True
    show_findings: bool = True
    show_sources: bool = True
    show_performance_metrics: bool = True
    show_terminal_logs: bool = True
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
        data = dict(presets.get(mode, presets["developer"]))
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


_SENSITIVE_COL_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "credential",
    "auth_hash",
    "ssn",
)


def _redact_secret_str(text: str) -> str:
    import re

    out = str(text or "")
    for pat, repl in (
        (r"\b(sk-[A-Za-z0-9_\-]{12,})\b", "[REDACTED_KEY]"),
        (r"\b(AIza[0-9A-Za-z\-_]{20,})\b", "[REDACTED_GOOGLE_KEY]"),
        (r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b", "[REDACTED_TOKEN]"),
        (r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", r"\1[REDACTED]"),
        (r"(?i)(password|passwd|secret|api[_-]?key|token|authorization)\s*[:=]\s*['\"]?([^\s'\",;]{4,})['\"]?", r"\1=[REDACTED]"),
    ):
        out = re.sub(pat, repl, out)
    return out


def _is_sensitive_key(name: str) -> bool:
    low = (name or "").lower()
    return any(tok in low for tok in _SENSITIVE_COL_TOKENS)


# --- A. Agent Intelligence Visualization Payloads ---


class AgentIntentChange(BaseModel):
    model_config = ConfigDict(extra="allow")
    revision: int = 1
    previous_intent: str = ""
    new_intent: str = ""
    reason: str = ""
    timestamp: str = ""


class AgentIntentPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    user_request: str = ""
    interpreted_intent: str = ""
    main_objective: str = ""
    category: str = "research"
    execution_mode: str = "parallel_search_and_llm"
    expected_deliverables: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    intent_changes: list[AgentIntentChange] = Field(default_factory=list)


class ExecutionPlanStepItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    step_id: str = ""
    title: str
    status: Literal["pending", "active", "completed", "failed", "skipped"] = "pending"
    depends_on: list[str] = Field(default_factory=list)
    detail: str = ""
    duration_ms: float | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_step_id(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("step_id"):
            out = dict(data)
            out["step_id"] = str(out.get("id") or out.get("title") or "step")[:32]
            return out
        return data


class ExecutionPlanPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    steps: list[ExecutionPlanStepItem] = Field(default_factory=list)
    plan_note: str = ""
    progress_percent: float | None = Field(default=None, ge=0.0, le=100.0)


class AgentActivityItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    call_id: str = ""
    tool_name: str
    activity_type: str = "tool"
    operation: str = ""
    mcp_server: str = "vision"
    start_time: str = ""
    duration_ms: float | None = None
    status: Literal["running", "completed", "failed", "retrying"] = "running"
    input_summary: str = ""
    output_summary: str = ""
    error: str = ""

    @model_validator(mode="before")
    @classmethod
    def _redact_activity(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for k in ("input_summary", "output_summary", "error", "operation"):
            if out.get(k):
                out[k] = _redact_secret_str(str(out[k]))
        return out


class AgentActivityPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    activities: list[AgentActivityItem] = Field(default_factory=list)
    active_filter: str = ""

    @model_validator(mode="before")
    @classmethod
    def _coerce_events(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("activities") and isinstance(data.get("events"), list):
            out = dict(data)
            out["activities"] = data["events"]
            return out
        return data


class ContextItemEntry(BaseModel):
    model_config = ConfigDict(extra="allow")
    context_id: str = ""
    source_name: str
    source_type: str = "file"
    relevance: str = ""
    reason: str = ""
    active: bool = True
    content_preview: str = ""
    source_ref: str = ""
    tokens: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_reason(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("reason") and out.get("relevance"):
            out["reason"] = str(out["relevance"])
        if not out.get("relevance") and out.get("reason"):
            out["relevance"] = str(out["reason"])
        if out.get("content_preview"):
            out["content_preview"] = _redact_secret_str(str(out["content_preview"]))
        return out


class ContextExplorerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    items: list[ContextItemEntry] = Field(default_factory=list)
    filter_query: str = ""


class AgentNeuralNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    node_type: str = "task"
    status: Literal["pending", "active", "completed", "failed", "idle"] = "idle"
    group: str | None = None
    description: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)


class AgentNeuralEdge(BaseModel):
    model_config = ConfigDict(extra="allow")
    source: str
    target: str
    label: str | None = None
    active: bool = False


class AgentNeuralGraphPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    nodes: list[AgentNeuralNode] = Field(default_factory=list)
    edges: list[AgentNeuralEdge] = Field(default_factory=list)
    active_path: list[str] = Field(default_factory=list)
    layout: Literal["cose", "breadthfirst", "circle", "grid"] = "breadthfirst"


class TerminalEntryItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    event_id: str = ""
    timestamp: str = ""
    level: Literal["INFO", "WARN", "ERROR", "TOOL", "DEBUG"] = "INFO"
    source: str = ""
    message: str = ""
    detail: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _normalize_entry(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        lvl = str(out.get("level") or "INFO").upper()
        if lvl == "WARNING":
            lvl = "WARN"
        if lvl not in {"INFO", "WARN", "ERROR", "TOOL", "DEBUG"}:
            lvl = "INFO"
        out["level"] = lvl
        out["message"] = _redact_secret_str(str(out.get("message") or ""))
        return out


class TerminalPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    entries: list[TerminalEntryItem] = Field(default_factory=list)
    auto_scroll: bool = True

    @model_validator(mode="before")
    @classmethod
    def _coerce_logs(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("entries") and isinstance(data.get("logs"), list):
            out = dict(data)
            out["entries"] = data["logs"]
            return out
        return data


class ToolLatencyItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    tool_name: str
    duration_ms: float = 0.0
    status: str = "completed"


class AgentPerformancePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    task_id: str = ""
    task_duration_ms: float | None = None
    model: str = ""
    provider: str = ""
    token_usage: dict[str, int] = Field(default_factory=dict)
    throughput_tps: float | None = None
    tool_latencies: list[ToolLatencyItem] = Field(default_factory=list)
    system_metrics: dict[str, Any] = Field(default_factory=dict)


# --- B. Developer and Software Engineering Visualization Payloads ---


class ApiEndpointItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    path: str
    summary: str = ""
    status_code: int | None = None
    latency_ms: float | None = None
    request_schema: dict[str, Any] | str | None = None
    response_schema: dict[str, Any] | str | None = None
    sample_request: Any = None
    sample_response: Any = None
    headers: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _sanitize_headers(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if out.get("method"):
            out["method"] = str(out["method"]).upper()
        hdrs = out.get("headers")
        if isinstance(hdrs, dict):
            out["headers"] = {
                k: ("[REDACTED]" if _is_sensitive_key(str(k)) else _redact_secret_str(str(v)))
                for k, v in hdrs.items()
            }
        return out


class ApiExplorerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    base_url: str = ""
    endpoints: list[ApiEndpointItem] = Field(default_factory=list)


class DbColumnSpec(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    type: str = "TEXT"
    primary_key: bool = False
    nullable: bool = True
    foreign_key: str | None = None


class DbTableSpec(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: str
    row_count: int | None = None
    columns: list[DbColumnSpec] = Field(default_factory=list)


class DbRelationshipSpec(BaseModel):
    model_config = ConfigDict(extra="allow")
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    cardinality: str = "many-to-one"


class DatabaseExplorerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    engine: str = "sqlite"
    database_name: str = ""
    tables: list[DbTableSpec] = Field(default_factory=list)
    relationships: list[DbRelationshipSpec] = Field(default_factory=list)
    query: str = ""
    query_columns: list[str] = Field(default_factory=list)
    query_rows: list[dict[str, Any] | list[Any]] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _redact_db_secrets(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        # Never allow connection strings with passwords or sensitive row columns
        for k in ("connection_string", "dsn", "password", "credentials"):
            out.pop(k, None)
        cols = [str(c) for c in (out.get("query_columns") or [])]
        rows = out.get("query_rows") or []
        clean_rows: list[Any] = []
        for row in rows:
            if isinstance(row, dict):
                clean_rows.append(
                    {
                        k: ("[REDACTED]" if _is_sensitive_key(str(k)) else row[k])
                        for k in row
                    }
                )
            elif isinstance(row, list):
                clean_rows.append(
                    [
                        "[REDACTED]" if (idx < len(cols) and _is_sensitive_key(cols[idx])) else val
                        for idx, val in enumerate(row)
                    ]
                )
            else:
                clean_rows.append(row)
        out["query_rows"] = clean_rows
        return out


class FileExplorerEntry(BaseModel):
    model_config = ConfigDict(extra="allow")
    path: str
    name: str = ""
    is_dir: bool = False
    size_bytes: int | None = None
    modified_at: str = ""
    status: Literal["unchanged", "added", "modified", "deleted", "renamed"] = "unchanged"
    language: str = ""
    lines: int | None = None
    preview: str = ""

    @model_validator(mode="before")
    @classmethod
    def _fill_name(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("name") and data.get("path"):
            out = dict(data)
            out["name"] = str(out["path"]).replace("\\", "/").rstrip("/").split("/")[-1]
            return out
        return data


class FileExplorerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    root_path: str = ""
    files: list[FileExplorerEntry] = Field(default_factory=list)
    selected_path: str = ""


class CodeDiffFile(BaseModel):
    model_config = ConfigDict(extra="allow")
    filename: str
    language: str = "plaintext"
    old_code: str = ""
    new_code: str = ""
    diff_text: str = ""
    added_lines: int = 0
    removed_lines: int = 0
    approval_status: Literal["pending", "approved", "rejected"] = "pending"


class CodeDiffPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    files: list[CodeDiffFile] = Field(default_factory=list)
    active_file: str | None = None
    summary: str = ""


class DebuggerFrame(BaseModel):
    model_config = ConfigDict(extra="allow")
    file: str
    line: int = 1
    function: str = "<module>"
    code_context: list[str] = Field(default_factory=list)
    start_line: int = 1
    highlight_line: int | None = None
    locals: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _redact_locals(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("locals"), dict):
            out = dict(data)
            out["locals"] = {
                k: ("[REDACTED]" if _is_sensitive_key(str(k)) else v)
                for k, v in out["locals"].items()
            }
            return out
        return data


class DebuggerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    error_type: str = "Exception"
    message: str = ""
    severity: Literal["error", "warning", "critical"] = "error"
    frames: list[DebuggerFrame] = Field(default_factory=list)
    traceback: str = ""
    variables: dict[str, Any] = Field(default_factory=dict)
    suggestion: str = ""


class ArchitectureNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    layer: str = "core"
    kind: str = "module"
    description: str = ""
    dependencies: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class ArchitectureEdge(BaseModel):
    model_config = ConfigDict(extra="allow")
    source: str
    target: str
    protocol: str = ""
    label: str = ""
    bidirectional: bool = False


class ArchitectureMapPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    nodes: list[ArchitectureNode] = Field(default_factory=list)
    edges: list[ArchitectureEdge] = Field(default_factory=list)
    layout: Literal["cose", "breadthfirst", "circle", "grid"] = "breadthfirst"

    @model_validator(mode="before")
    @classmethod
    def _coerce_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if not out.get("nodes") and isinstance(out.get("modules"), list):
            out["nodes"] = out["modules"]
        if not out.get("edges") and isinstance(out.get("connections"), list):
            out["edges"] = out["connections"]
        return out


class NetworkRequestItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    method: str = "GET"
    url: str = ""
    endpoint: str = ""
    status_code: int | None = None
    latency_ms: float | None = None
    size_bytes: int | None = None
    state: Literal["active", "completed", "failed", "pending"] = "completed"
    protocol: str = "HTTP/1.1"
    timestamp: str = ""


class NetworkMonitorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    requests: list[NetworkRequestItem] = Field(default_factory=list)
    throughput_kbps: float | None = None
    active_connections: int = 0
    error_rate_pct: float = 0.0


# --- C. Data and Information Visualization Payloads ---


class DataTableColumn(BaseModel):
    model_config = ConfigDict(extra="allow")
    key: str
    label: str = ""
    type: Literal["string", "number", "boolean", "date", "badge"] = "string"
    sortable: bool = True
    visible: bool = True

    @model_validator(mode="before")
    @classmethod
    def _fill_label(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("label") and data.get("key"):
            out = dict(data)
            out["label"] = str(out["key"]).replace("_", " ").title()
            return out
        return data


class DataTablePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    columns: list[DataTableColumn] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    page_size: int = Field(default=15, ge=5, le=200)
    searchable: bool = True
    default_sort: str | None = None


class GeoPoint(BaseModel):
    model_config = ConfigDict(extra="allow")
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    label: str = ""


class GeoMarker(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    label: str
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    category: str = "location"
    description: str = ""


class GeoRoute(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    name: str = ""
    points: list[GeoPoint] = Field(default_factory=list)
    distance_km: float | None = None
    duration_min: float | None = None


class GeospatialMapPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    center: GeoPoint | None = None
    zoom: float = Field(default=5.0, ge=1.0, le=20.0)
    markers: list[GeoMarker] = Field(default_factory=list)
    routes: list[GeoRoute] = Field(default_factory=list)


class WorkflowStateNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    label: str
    kind: Literal["start", "task", "decision", "end"] = "task"
    status: Literal["pending", "active", "completed", "failed"] = "pending"
    description: str = ""


class WorkflowTransition(BaseModel):
    model_config = ConfigDict(extra="allow")
    from_state: str
    to_state: str
    condition: str = ""
    label: str = ""


class WorkflowSimulatorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    workflow_name: str = ""
    states: list[WorkflowStateNode] = Field(default_factory=list)
    transitions: list[WorkflowTransition] = Field(default_factory=list)
    initial_state: str = ""
    active_state: str = ""
    step_history: list[str] = Field(default_factory=list)


class DocumentSectionItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    heading: str
    content: str = ""
    page: int | None = None


class DocumentCitationItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    label: str
    source: str = ""
    url: str | None = None
    quote: str = ""

    @field_validator("url")
    @classmethod
    def _check_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


class DocumentViewerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    document_title: str = ""
    source_url: str | None = None
    author: str = ""
    published_at: str = ""
    summary: str = ""
    sections: list[DocumentSectionItem] = Field(default_factory=list)
    citations: list[DocumentCitationItem] = Field(default_factory=list)

    @field_validator("source_url")
    @classmethod
    def _check_source_url(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        return _validate_http_url(v)


class MediaInspectorItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    title: str = ""
    url: str
    media_type: str = "image"
    width: int | None = None
    height: int | None = None
    format: str = ""
    size_bytes: int | None = None
    color_space: str = ""
    dpi: int | None = None
    caption: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def _check_media_url(cls, v: str) -> str:
        val = (v or "").strip()
        if val.startswith("data:image/"):
            return val
        return _validate_http_url(val)


class MediaInspectorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[MediaInspectorItem] = Field(default_factory=list)
    active_index: int = Field(default=0, ge=0)


class DecisionAlternative(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    description: str = ""


class DecisionCriterion(BaseModel):
    model_config = ConfigDict(extra="allow")
    key: str
    label: str
    weight: float = Field(default=1.0, ge=0.0, le=100.0)
    higher_is_better: bool = True


class DecisionMatrixPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    alternatives: list[DecisionAlternative] = Field(default_factory=list)
    criteria: list[DecisionCriterion] = Field(default_factory=list)
    scores: dict[str, dict[str, Any]] = Field(default_factory=dict)
    measured_fields: list[str] = Field(default_factory=list)
    estimated_fields: list[str] = Field(default_factory=list)
    recommendation: str = ""
    trade_offs: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _coerce_options(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("alternatives") and isinstance(data.get("options"), list):
            out = dict(data)
            out["alternatives"] = data["options"]
            return out
        return data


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
    research_session_id: str | None = None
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
    "agent_intent": AgentIntentPayload,
    "execution_plan": ExecutionPlanPayload,
    "agent_activity": AgentActivityPayload,
    "context_explorer": ContextExplorerPayload,
    "agent_neural_graph": AgentNeuralGraphPayload,
    "terminal": TerminalPayload,
    "agent_performance": AgentPerformancePayload,
    "api_explorer": ApiExplorerPayload,
    "database_explorer": DatabaseExplorerPayload,
    "file_explorer": FileExplorerPayload,
    "code_diff": CodeDiffPayload,
    "debugger": DebuggerPayload,
    "architecture_map": ArchitectureMapPayload,
    "network_monitor": NetworkMonitorPayload,
    "data_table": DataTablePayload,
    "geospatial_map": GeospatialMapPayload,
    "workflow_simulator": WorkflowSimulatorPayload,
    "document_viewer": DocumentViewerPayload,
    "media_inspector": MediaInspectorPayload,
    "decision_matrix": DecisionMatrixPayload,
}


def _merge_source_lists(*groups: list[Any]) -> list[dict[str, Any]]:
    """Normalize and deduplicate SourceLink items by URL across source lists."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for grp in groups:
        for raw in grp or []:
            try:
                item = raw if isinstance(raw, SourceLink) else SourceLink.model_validate(raw)
            except Exception:
                continue
            key = item.url.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(item.model_dump())
    return out


_SOURCE_SUPPORTED_VIZ_TYPES = frozenset(ALL_VIZ_TYPES) - {"webpage", "circular_scanner", "custom_hud"}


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

    if extra_sources or merged.get("sources"):
        combined = _merge_source_lists(
            list(merged.get("sources") or []),
            list(extra_sources or []),
        )
        if viz_type in _SOURCE_SUPPORTED_VIZ_TYPES:
            merged["sources"] = combined
        if viz_type == "research" and not merged.get("results") and combined:
            merged["results"] = [
                {
                    "title": s["title"],
                    "url": s["url"],
                    "source": s.get("source"),
                    "snippet": s.get("snippet", ""),
                    "credibility": s.get("credibility", "web"),
                    "verified": bool(s.get("verified", True)),
                }
                for s in combined
            ]
        elif viz_type == "document_viewer" and not merged.get("citations") and combined:
            merged["citations"] = [
                {
                    "id": f"cit-{i + 1}",
                    "label": str(i + 1),
                    "source": s.get("title") or s.get("source") or s["url"],
                    "url": s["url"],
                    "quote": s.get("snippet", ""),
                }
                for i, s in enumerate(combined)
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
    if interactions and interactions.get("research_session_id") and "research_session_id" not in merged:
        merged["research_session_id"] = str(interactions["research_session_id"])

    model_cls = _VIZ_PAYLOAD_MODELS[viz_type]
    validated = model_cls.model_validate(merged)
    return validated.model_dump()


BrowserInstanceState = Literal["active", "hidden", "closed", "unavailable"]


class SourceClickEvent(BaseModel):
    """Normalized source-link click event routed to a HUD-scoped browser instance."""

    model_config = ConfigDict(extra="allow")
    source_id: str = ""
    originating_hud_id: str
    research_session_id: str = "default"
    source_url: str
    source_title: str = ""
    originating_hud_title: str = ""

    @field_validator("source_url")
    @classmethod
    def _check_source_url(cls, v: str) -> str:
        return _validate_http_url(v)

    @field_validator("originating_hud_id")
    @classmethod
    def _check_hud_id(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("originating_hud_id cannot be empty.")
        return cleaned

    @field_validator("research_session_id")
    @classmethod
    def _norm_session_id(cls, v: str) -> str:
        return (v or "default").strip() or "default"


class BrowserTabRecord(BaseModel):
    """Tracks a single tab inside a HUD-scoped Multi-Search Browser instance."""

    model_config = ConfigDict(extra="allow")
    tab_id: str
    browser_id: str
    source_id: str = ""
    source_url: str = ""
    current_url: str = ""
    title: str = ""
    is_active: bool = False
    created_at: str = ""
    last_used_at: str = ""


class BrowserInstanceRecord(BaseModel):
    """Persistent registry entry linking an originating HUD to its dedicated browser instance."""

    model_config = ConfigDict(extra="allow")
    browser_id: str
    originating_hud_id: str
    originating_hud_title: str = ""
    research_session_id: str = "default"
    source_ids: list[str] = Field(default_factory=list)
    tab_ids: list[str] = Field(default_factory=list)
    active_tab_id: str = ""
    tabs: list[BrowserTabRecord] = Field(default_factory=list)
    created_at: str = ""
    last_used_at: str = ""
    instance_state: BrowserInstanceState = "active"


class VisualizationRecord(BaseModel):
    """Serializable metadata + payload snapshot for a persistent visualization."""

    viz_id: str
    viz_type: VizType
    title: str
    window_mode: WindowMode
    geometry: WindowGeometry
    research_session_id: str = "default"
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
