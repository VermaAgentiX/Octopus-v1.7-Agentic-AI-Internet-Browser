"""Verified NDJSON stream parser for `agy --output-format stream-json`."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

_PERMISSION_ERR_RE = re.compile(
    r"(permission\s+denied|not\s+authorized|authorization\s+required|"
    r"approval\s+required|tool\s+permission|denied\s+by\s+policy|"
    r"requires\s+approval|request-review|unauthorized)",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class AntigravityStreamEvent:
    """Normalized event parsed from `agy --output-format stream-json` NDJSON output."""

    kind: str  # init | thinking | text_delta | tool_start | tool_done | tool_error | result | error | stderr | unknown
    conversation_id: str = ""
    step_index: int | None = None
    text: str = ""
    tool_name: str = ""
    tool_parameters: dict[str, Any] = field(default_factory=dict)
    tool_output: str = ""
    error_type: str = ""
    error_message: str = ""
    permission_denied: bool = False
    duration_seconds: float | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


def is_permission_error_text(text: str) -> bool:
    return bool(text and _PERMISSION_ERR_RE.search(text))


def format_permission_guidance(tool_name: str = "", detail: str = "") -> str:
    """Produce a clear, safe user-facing explanation when Antigravity denies tool permissions."""
    target = f" for `{tool_name}`" if tool_name else ""
    reason = f" ({detail.strip()})" if detail and detail.strip() else ""
    return (
        f"Antigravity tool permission was denied{target}{reason}. "
        "Authorize the tool or MCP server in your Antigravity CLI permissions (`/permissions` or `agy mcp list`), "
        "then retry the request."
    )


def parse_ndjson_line(raw_line: str) -> AntigravityStreamEvent | None:
    """Parse one stdout line from `agy --output-format stream-json`.

    Verified event schemas from `agy` CLI v1.6.6:
      - {"event":"init","conversation_id":"...","init":{...}}
      - {"event":"step_update","step_update":{"conversation_id":"...","step_index":N,"state":"ACTIVE|DONE|ERROR","step_type":"user_input|system_message|agent_response|tool",...}}
      - {"event":"result","result":{"conversation_id":"...","status":"SUCCESS|ERROR","response":"...","error":"...",...}}
    """
    line = (raw_line or "").strip()
    if not line:
        return None

    if not line.startswith("{"):
        if line.lower().startswith("error:"):
            msg = line[6:].strip() or line
            return AntigravityStreamEvent(
                kind="error",
                error_message=msg,
                permission_denied=is_permission_error_text(msg),
            )
        return None

    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None

    if not isinstance(obj, dict):
        return None

    event_name = str(obj.get("event") or "").strip().lower()
    if event_name == "init":
        conv_id = str(obj.get("conversation_id") or "").strip()
        return AntigravityStreamEvent(
            kind="init",
            conversation_id=conv_id,
            raw=obj,
        )

    if event_name == "step_update":
        su = obj.get("step_update")
        if not isinstance(su, dict):
            return AntigravityStreamEvent(kind="unknown", raw=obj)

        conv_id = str(su.get("conversation_id") or obj.get("conversation_id") or "").strip()
        step_index = su.get("step_index") if isinstance(su.get("step_index"), int) else None
        state = str(su.get("state") or "").strip().upper()
        step_type = str(su.get("step_type") or "").strip().lower()
        duration = su.get("duration_seconds")
        duration_f = float(duration) if isinstance(duration, (int, float)) else None
        usage = su.get("usage") if isinstance(su.get("usage"), dict) else {}

        if step_type == "tool":
            tool_info = su.get("tool_info") if isinstance(su.get("tool_info"), dict) else {}
            tool_name = str(su.get("tool_name") or tool_info.get("name") or "tool").strip()
            params = tool_info.get("parameters") if isinstance(tool_info.get("parameters"), dict) else {}
            output = str(tool_info.get("output") or "")
            err_obj = tool_info.get("error") if isinstance(tool_info.get("error"), dict) else {}
            err_type = str(err_obj.get("type") or "")
            err_msg = str(err_obj.get("message") or "")
            if not err_msg and state == "ERROR":
                err_msg = output or f"Tool '{tool_name}' failed."
            perm_denied = is_permission_error_text(err_msg) or is_permission_error_text(output)

            if state == "ERROR" or err_msg:
                return AntigravityStreamEvent(
                    kind="tool_error",
                    conversation_id=conv_id,
                    step_index=step_index,
                    tool_name=tool_name,
                    tool_parameters=params,
                    tool_output=output,
                    error_type=err_type or "TOOL_ERROR",
                    error_message=err_msg,
                    permission_denied=perm_denied,
                    duration_seconds=duration_f,
                    raw=obj,
                )
            if state == "DONE":
                return AntigravityStreamEvent(
                    kind="tool_done",
                    conversation_id=conv_id,
                    step_index=step_index,
                    tool_name=tool_name,
                    tool_parameters=params,
                    tool_output=output,
                    duration_seconds=duration_f,
                    raw=obj,
                )
            return AntigravityStreamEvent(
                kind="tool_start",
                conversation_id=conv_id,
                step_index=step_index,
                tool_name=tool_name,
                tool_parameters=params,
                raw=obj,
            )

        if step_type in {"thinking", "thought"}:
            return AntigravityStreamEvent(
                kind="thinking",
                conversation_id=conv_id,
                step_index=step_index,
                duration_seconds=duration_f,
                raw=obj,
            )

        if step_type == "agent_response":
            delta = str(su.get("text_delta") or "")
            if delta:
                return AntigravityStreamEvent(
                    kind="text_delta",
                    conversation_id=conv_id,
                    step_index=step_index,
                    text=delta,
                    duration_seconds=duration_f,
                    usage=usage,
                    raw=obj,
                )
            if state == "ACTIVE":
                return AntigravityStreamEvent(
                    kind="thinking",
                    conversation_id=conv_id,
                    step_index=step_index,
                    raw=obj,
                )
            return AntigravityStreamEvent(
                kind="unknown",
                conversation_id=conv_id,
                step_index=step_index,
                duration_seconds=duration_f,
                usage=usage,
                raw=obj,
            )

        return AntigravityStreamEvent(
            kind="unknown",
            conversation_id=conv_id,
            step_index=step_index,
            raw=obj,
        )

    if event_name == "result":
        res = obj.get("result")
        if not isinstance(res, dict):
            return AntigravityStreamEvent(kind="unknown", raw=obj)
        conv_id = str(res.get("conversation_id") or obj.get("conversation_id") or "").strip()
        status = str(res.get("status") or "").strip().upper()
        response_text = str(res.get("response") or "")
        err_msg = str(res.get("error") or "")
        duration = res.get("duration_seconds")
        duration_f = float(duration) if isinstance(duration, (int, float)) else None
        usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
        perm_denied = is_permission_error_text(err_msg)
        if status and status != "SUCCESS" or err_msg:
            return AntigravityStreamEvent(
                kind="error",
                conversation_id=conv_id,
                text=response_text,
                error_message=err_msg or f"Antigravity CLI returned status {status}.",
                permission_denied=perm_denied,
                duration_seconds=duration_f,
                usage=usage,
                raw=obj,
            )
        return AntigravityStreamEvent(
            kind="result",
            conversation_id=conv_id,
            text=response_text,
            duration_seconds=duration_f,
            usage=usage,
            raw=obj,
        )

    return AntigravityStreamEvent(kind="unknown", raw=obj)
