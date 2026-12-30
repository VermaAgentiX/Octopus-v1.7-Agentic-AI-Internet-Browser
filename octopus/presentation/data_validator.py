"""Strict validator for structured visualization payloads before HUD rendering."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from octopus.config import ALLOWED_WEB_SCHEMES
from octopus.core.models import ALL_VIZ_TYPES, validate_viz_payload


@dataclass
class ValidationResult:
    valid: bool
    normalized: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _is_finite_number(val: Any) -> bool:
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return math.isfinite(float(val))
    try:
        num = float(val)
        return math.isfinite(num)
    except (TypeError, ValueError):
        return False


def _valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse((url or "").strip())
        return parsed.scheme.lower() in ALLOWED_WEB_SCHEMES and bool(parsed.netloc)
    except Exception:
        return False


class DataValidator:
    """Validates chart, KPI, comparison, source, diagram, code, diff, and map payloads."""

    def validate_block(self, block: dict[str, Any]) -> ValidationResult:
        if not isinstance(block, dict):
            return ValidationResult(valid=False, errors=["Block must be a dictionary."])

        btype = str(block.get("type") or "").lower().strip()
        if not btype:
            return ValidationResult(valid=False, errors=["Block missing 'type'."])

        if btype == "chart":
            return self._validate_chart(block)
        if btype in {"kpi", "kpis", "statistics"}:
            return self._validate_kpis(block)
        if btype == "comparison":
            return self._validate_comparison(block)
        if btype in {"source", "sources", "search_results"}:
            return self._validate_sources(block)
        if btype in {"diagram", "flow", "architecture"}:
            return self._validate_diagram(block)
        if btype == "code":
            return self._validate_code(block)
        if btype == "diff":
            return self._validate_diff(block)
        if btype == "error":
            return self._validate_error(block)
        if btype in {"map", "navigation", "location"}:
            return self._validate_navigation(block)
        if btype in {"timeline", "activity"}:
            return self._validate_timeline(block)
        if btype in {"image", "images", "image_gallery"}:
            return self._validate_images(block)
        if btype == "text":
            text = str(block.get("text") or block.get("summary") or "").strip()
            out_txt: dict[str, Any] = {"type": "text", "title": str(block.get("title") or ""), "text": text}
            if isinstance(block.get("sections"), list):
                out_txt["sections"] = list(block["sections"])
            if isinstance(block.get("findings"), list):
                out_txt["findings"] = list(block["findings"])
            if isinstance(block.get("sources"), list):
                out_txt["sources"] = list(block["sources"])
            return ValidationResult(valid=bool(text or out_txt.get("sections")), normalized=out_txt)
        if btype in ALL_VIZ_TYPES:
            try:
                content = dict(block)
                title = str(content.pop("title", "") or btype.replace("_", " ").title())
                content.pop("type", None)
                normalized = validate_viz_payload(btype, content)  # type: ignore[arg-type]
                normalized["type"] = btype
                normalized["title"] = title
                return ValidationResult(valid=True, normalized=normalized)
            except Exception as exc:
                return ValidationResult(valid=False, errors=[f"Validation failed for {btype}: {exc}"])
        return ValidationResult(valid=True, normalized=dict(block))

    def _validate_chart(self, block: dict[str, Any]) -> ValidationResult:
        chart_type = str(block.get("chart_type") or "bar").lower()
        if chart_type not in {"bar", "line", "pie", "area", "scatter", "radar"}:
            chart_type = "bar"
        title = str(block.get("title") or "Chart")
        data = block.get("data") or {}

        # Accept either {"labels": [...], "values": [...]} or {"series": [{"name", "x", "y"}]}
        series: list[dict[str, Any]] = []
        if isinstance(block.get("series"), list):
            for s in block["series"]:
                if not isinstance(s, dict):
                    continue
                xs = list(s.get("x") or [])
                ys = [float(y) for y in (s.get("y") or []) if _is_finite_number(y)]
                if xs and ys and len(xs) == len(ys):
                    series.append({"name": str(s.get("name") or title), "x": [str(x) for x in xs], "y": ys})
        elif isinstance(data, dict):
            labels = list(data.get("labels") or [])
            values = list(data.get("values") or [])
            if labels and values and len(labels) == len(values) and all(_is_finite_number(v) for v in values):
                series.append({
                    "name": str(data.get("series_name") or title),
                    "x": [str(lbl) for lbl in labels],
                    "y": [float(v) for v in values],
                })
            elif isinstance(data.get("series"), list):
                for s in data["series"]:
                    if isinstance(s, dict):
                        xs = list(s.get("x") or [])
                        ys = [float(y) for y in (s.get("y") or []) if _is_finite_number(y)]
                        if xs and ys and len(xs) == len(ys):
                            series.append({"name": str(s.get("name") or title), "x": [str(x) for x in xs], "y": ys})

        if not series:
            return ValidationResult(valid=False, errors=["Chart requires matching finite numeric values and labels."])
        return ValidationResult(
            valid=True,
            normalized={
                "type": "chart",
                "chart_type": chart_type,
                "title": title,
                "x_label": str(block.get("x_label") or ""),
                "y_label": str(block.get("y_label") or ""),
                "series": series,
            },
        )

    def _validate_kpis(self, block: dict[str, Any]) -> ValidationResult:
        raw_items = block.get("items") or block.get("kpis") or []
        items: list[dict[str, Any]] = []
        for it in raw_items:
            if isinstance(it, dict) and it.get("label") is not None and it.get("value") is not None:
                items.append(
                    {
                        "label": str(it["label"]),
                        "value": it["value"],
                        "delta": str(it["delta"]) if it.get("delta") is not None else None,
                        "trend": it.get("trend") if it.get("trend") in {"up", "down", "neutral"} else None,
                    }
                )
        if not items:
            return ValidationResult(valid=False, errors=["KPI block has no valid items."])
        return ValidationResult(valid=True, normalized={"type": "kpi", "title": str(block.get("title") or "Metrics"), "items": items})

    def _validate_comparison(self, block: dict[str, Any]) -> ValidationResult:
        entities = [e for e in (block.get("entities") or []) if isinstance(e, dict) and e.get("name")]
        criteria = [c for c in (block.get("criteria") or []) if isinstance(c, dict) and c.get("key") and c.get("label")]
        values = block.get("values") if isinstance(block.get("values"), dict) else {}
        if not entities or not criteria:
            return ValidationResult(valid=False, errors=["Comparison requires entities and criteria."])
        return ValidationResult(
            valid=True,
            normalized={
                "type": "comparison",
                "title": str(block.get("title") or "Comparison"),
                "entities": entities,
                "criteria": criteria,
                "values": values,
                "verdict": str(block.get("verdict") or ""),
            },
        )

    def _validate_sources(self, block: dict[str, Any]) -> ValidationResult:
        raw = block.get("results") or block.get("sources") or block.get("items") or []
        valid_items: list[dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not _valid_http_url(url):
                continue
            valid_items.append(
                {
                    "title": str(item.get("title") or url),
                    "url": url,
                    "snippet": str(item.get("snippet") or item.get("excerpt") or ""),
                    "source": str(item.get("source") or item.get("source_name") or urlparse(url).netloc.replace("www.", "")),
                    "credibility": str(item.get("credibility") or "web"),
                    "verified": bool(item.get("verified", False)),
                }
            )
        if not valid_items:
            return ValidationResult(valid=False, errors=["No valid http/https sources."])
        return ValidationResult(
            valid=True,
            normalized={"type": "sources", "title": str(block.get("title") or "Sources"), "results": valid_items},
        )

    def _validate_diagram(self, block: dict[str, Any]) -> ValidationResult:
        nodes = block.get("nodes") or []
        edges = block.get("edges") or []
        mermaid_code = str(block.get("mermaid_code") or "").strip()
        if not mermaid_code and not nodes:
            return ValidationResult(valid=False, errors=["Diagram requires mermaid_code or nodes/edges."])
        return ValidationResult(
            valid=True,
            normalized={
                "type": "diagram",
                "diagram_type": str(block.get("diagram_type") or "flowchart"),
                "title": str(block.get("title") or "Diagram"),
                "mermaid_code": mermaid_code,
                "nodes": list(nodes),
                "edges": list(edges),
                "caption": str(block.get("caption") or ""),
            },
        )

    def _validate_code(self, block: dict[str, Any]) -> ValidationResult:
        files = block.get("files") or []
        if not files and block.get("code"):
            files = [{"filename": str(block.get("filename") or "snippet.py"), "language": str(block.get("language") or "python"), "code": str(block["code"])}]
        clean_files = [
            {
                "filename": str(f.get("filename") or f"file_{i}.txt"),
                "language": str(f.get("language") or "plaintext"),
                "code": str(f.get("code") or ""),
                "highlights": [int(x) for x in (f.get("highlights") or []) if isinstance(x, int)],
                "notes": str(f.get("notes") or ""),
            }
            for i, f in enumerate(files)
            if isinstance(f, dict) and f.get("code") is not None
        ]
        if not clean_files:
            return ValidationResult(valid=False, errors=["Code block requires at least one file."])
        return ValidationResult(valid=True, normalized={"type": "code", "title": str(block.get("title") or "Code"), "files": clean_files})

    def _validate_diff(self, block: dict[str, Any]) -> ValidationResult:
        diff_text = str(block.get("diff") or "").strip()
        files = list(block.get("files") or [])
        if not diff_text and not files:
            return ValidationResult(valid=False, errors=["Diff block requires diff text or files."])
        return ValidationResult(
            valid=True,
            normalized={"type": "diff", "title": str(block.get("title") or "File Changes"), "diff": diff_text, "files": files},
        )

    def _validate_error(self, block: dict[str, Any]) -> ValidationResult:
        msg = str(block.get("message") or block.get("error") or "").strip()
        if not msg:
            return ValidationResult(valid=False, errors=["Error diagnostic requires a message."])
        return ValidationResult(
            valid=True,
            normalized={
                "type": "error",
                "title": str(block.get("title") or "Diagnostic"),
                "message": msg,
                "traceback": str(block.get("traceback") or ""),
                "suggestion": str(block.get("suggestion") or ""),
            },
        )

    def _validate_navigation(self, block: dict[str, Any]) -> ValidationResult:
        locations = list(block.get("locations") or [])
        route = block.get("route") or {}
        if not locations and not route and not block.get("destination"):
            return ValidationResult(valid=False, errors=["Navigation block requires location or route data."])
        return ValidationResult(
            valid=True,
            normalized={
                "type": "navigation",
                "title": str(block.get("title") or "Navigation"),
                "origin": str(block.get("origin") or ""),
                "destination": str(block.get("destination") or ""),
                "locations": locations,
                "route": route,
                "summary": str(block.get("summary") or ""),
            },
        )

    def _validate_timeline(self, block: dict[str, Any]) -> ValidationResult:
        events = [e for e in (block.get("events") or block.get("steps") or []) if isinstance(e, dict)]
        if not events:
            return ValidationResult(valid=False, errors=["Timeline requires at least one event."])
        return ValidationResult(valid=True, normalized={"type": "timeline", "title": str(block.get("title") or "Timeline"), "events": events})

    def _validate_images(self, block: dict[str, Any]) -> ValidationResult:
        imgs = [i for i in (block.get("images") or []) if isinstance(i, dict) and _valid_http_url(str(i.get("url") or ""))]
        if not imgs:
            return ValidationResult(valid=False, errors=["Image block requires valid http/https image URLs."])
        return ValidationResult(valid=True, normalized={"type": "image_gallery", "title": str(block.get("title") or "Visuals"), "images": imgs})
