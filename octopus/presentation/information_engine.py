"""Transforms raw agent text, structured JSON, and tool outputs into validated HUD blocks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from octopus.core.models import ALL_VIZ_TYPES
from octopus.presentation.data_validator import DataValidator

_CODE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```")
_MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*\n([\s\S]*?)```", flags=re.IGNORECASE)


@dataclass
class PresentationBlock:
    """Validated visual component ready for rendering inside a specialized HUD."""

    block_type: str
    title: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    density: str = "compact"  # compact | expanded | maximized


@dataclass
class PresentationBundle:
    """Structured presentation output produced by InformationPresentationEngine."""

    title: str
    summary_text: str = ""
    blocks: list[PresentationBlock] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    images: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class InformationPresentationEngine:
    """Converts raw/structured agent responses into validated visual blocks without fabricating data."""

    def __init__(self, validator: DataValidator | None = None) -> None:
        self.validator = validator or DataValidator()

    def build_bundle(
        self,
        *,
        title: str,
        raw_text: str = "",
        structured_payload: dict[str, Any] | None = None,
        sources: list[dict[str, Any]] | None = None,
        images: list[dict[str, Any]] | None = None,
        tool_events: list[dict[str, Any]] | None = None,
    ) -> PresentationBundle:
        blocks: list[PresentationBlock] = []
        summary_text = (raw_text or "").strip()

        # 1. Extract explicit structured panels/blocks from agent JSON if present
        if isinstance(structured_payload, dict):
            if structured_payload.get("spoken_summary") and not summary_text:
                summary_text = str(structured_payload["spoken_summary"]).strip()

            # Direct single block like {"type": "chart", ...}
            if structured_payload.get("type"):
                res = self.validator.validate_block(structured_payload)
                if res.valid:
                    blocks.append(
                        PresentationBlock(
                            block_type=res.normalized["type"],
                            title=str(res.normalized.get("title") or title),
                            data=res.normalized,
                        )
                    )

            # Multi-panel presentation format
            for panel in structured_payload.get("panels") or []:
                if not isinstance(panel, dict):
                    continue
                vtype = str(panel.get("viz_type") or "information")
                content = dict(panel.get("content") or {})
                if panel.get("sources") and not content.get("sources"):
                    content["sources"] = list(panel["sources"])
                p_title = str(panel.get("title") or title)
                converted = self._convert_panel_to_blocks(vtype, p_title, content)
                for blk in converted:
                    blocks.append(blk)
                if not summary_text and content.get("summary"):
                    summary_text = str(content["summary"])

        # 2. Extract Mermaid & Code blocks from raw markdown text if not already present
        if summary_text:
            for m in _MERMAID_BLOCK_RE.finditer(summary_text):
                code = m.group(1).strip()
                res = self.validator.validate_block(
                    {"type": "diagram", "title": "Architecture / Flow", "mermaid_code": code}
                )
                if res.valid:
                    blocks.append(PresentationBlock("diagram", "Architecture / Flow", res.normalized))

            code_files: list[dict[str, Any]] = []
            for idx, m in enumerate(_CODE_BLOCK_RE.finditer(summary_text)):
                lang = (m.group(1) or "plaintext").lower()
                if lang == "mermaid" or lang == "json":
                    continue
                code_body = m.group(2).rstrip()
                if code_body:
                    ext = {"python": "py", "javascript": "js", "typescript": "ts"}.get(lang, lang or "txt")
                    code_files.append({"filename": f"snippet_{idx + 1}.{ext}", "language": lang, "code": code_body})
            if code_files and not any(b.block_type == "code" for b in blocks):
                res = self.validator.validate_block({"type": "code", "title": "Source Code", "files": code_files})
                if res.valid:
                    blocks.append(PresentationBlock("code", "Source Code", res.normalized))

        # 3. Validate attached search sources (and collect any panel-level sources)
        raw_sources: list[Any] = list(sources or [])
        if isinstance(structured_payload, dict):
            if isinstance(structured_payload.get("sources"), list):
                raw_sources.extend(structured_payload["sources"])
            for panel in structured_payload.get("panels") or []:
                if isinstance(panel, dict):
                    p_sources = panel.get("sources") or (panel.get("content") or {}).get("sources") or []
                    if isinstance(p_sources, list):
                        raw_sources.extend(p_sources)
        clean_sources: list[dict[str, Any]] = []
        if raw_sources:
            res = self.validator.validate_block({"type": "sources", "results": raw_sources})
            if res.valid:
                clean_sources = list(res.normalized.get("results") or [])
                if not any(b.block_type == "sources" for b in blocks):
                    blocks.append(PresentationBlock("sources", "Verified Sources", res.normalized))

        # 4. Validate attached images
        clean_images: list[dict[str, Any]] = []
        if images:
            res = self.validator.validate_block({"type": "image_gallery", "images": images})
            if res.valid:
                clean_images = list(res.normalized.get("images") or [])
                blocks.append(PresentationBlock("image_gallery", "Visual References", res.normalized))

        # 5. Tool activity timeline if present
        if tool_events:
            res = self.validator.validate_block({"type": "timeline", "title": "Execution Activity", "events": tool_events})
            if res.valid:
                blocks.append(PresentationBlock("activity", "Execution Activity", res.normalized))

        return PresentationBundle(
            title=title,
            summary_text=summary_text,
            blocks=blocks,
            sources=clean_sources,
            images=clean_images,
        )

    def _convert_panel_to_blocks(
        self, viz_type: str, title: str, content: dict[str, Any]
    ) -> list[PresentationBlock]:
        out: list[PresentationBlock] = []
        if viz_type == "chart":
            res = self.validator.validate_block({"type": "chart", "title": title, **content})
            if res.valid:
                out.append(PresentationBlock("chart", title, res.normalized))
        elif viz_type == "comparison":
            res = self.validator.validate_block({"type": "comparison", "title": title, **content})
            if res.valid:
                out.append(PresentationBlock("comparison", title, res.normalized))
        elif viz_type == "dashboard":
            if content.get("kpis"):
                res = self.validator.validate_block({"type": "kpi", "title": title, "items": content["kpis"]})
                if res.valid:
                    out.append(PresentationBlock("kpi", title, res.normalized))
            for w in content.get("widgets") or []:
                if isinstance(w, dict) and w.get("kind") == "chart":
                    cfg = w.get("config") or {}
                    cres = self.validator.validate_block({"type": "chart", "title": w.get("title") or title, **cfg})
                    if cres.valid:
                        out.append(PresentationBlock("chart", str(w.get("title") or title), cres.normalized))
        elif viz_type in {"diagram", "knowledge_graph"}:
            res = self.validator.validate_block({"type": "diagram", "title": title, **content})
            if res.valid:
                out.append(PresentationBlock("diagram", title, res.normalized))
        elif viz_type == "code":
            res = self.validator.validate_block({"type": "code", "title": title, **content})
            if res.valid:
                out.append(PresentationBlock("code", title, res.normalized))
        elif viz_type == "timeline":
            res = self.validator.validate_block({"type": "timeline", "title": title, **content})
            if res.valid:
                out.append(PresentationBlock("timeline", title, res.normalized))
        elif viz_type == "research":
            if content.get("summary"):
                out.append(PresentationBlock("text", title, {"type": "text", "title": title, "text": content["summary"], "findings": content.get("findings") or []}))
            if content.get("results"):
                sres = self.validator.validate_block({"type": "sources", "title": "Sources", "results": content["results"]})
                if sres.valid:
                    out.append(PresentationBlock("sources", "Sources", sres.normalized))
        elif viz_type == "information":
            if content.get("facts"):
                kres = self.validator.validate_block({"type": "kpi", "title": "Key Facts", "items": content["facts"]})
                if kres.valid:
                    out.append(PresentationBlock("kpi", "Key Facts", kres.normalized))
            if content.get("summary") or content.get("sections"):
                out.append(
                    PresentationBlock(
                        "text",
                        title,
                        {
                            "type": "text",
                            "title": title,
                            "text": str(content.get("summary") or ""),
                            "sections": list(content.get("sections") or []),
                        },
                    )
                )
        elif viz_type in ALL_VIZ_TYPES:
            res = self.validator.validate_block({"type": viz_type, "title": title, **content})
            if res.valid:
                out.append(PresentationBlock(viz_type, title, res.normalized))
        return out
