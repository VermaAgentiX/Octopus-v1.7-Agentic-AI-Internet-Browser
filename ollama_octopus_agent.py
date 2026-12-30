"""CLI bridge connecting local Ollama (Qwen2.5 7B) to a running Octopus MCP server."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from fastmcp import Client

from octopus.agent.ollama_agent import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    OllamaOctopusAgent,
)

OLLAMA_URL = DEFAULT_OLLAMA_URL
OCTOPUS_URL = os.environ.get("OCTOPUS_MCP_URL", "http://127.0.0.1:8765/mcp")
MODEL = DEFAULT_OLLAMA_MODEL


def get_text(result: Any) -> str:
    """Convert FastMCP call_tool results to plain text or JSON."""
    if hasattr(result, "structured_content") and result.structured_content is not None:
        return json.dumps(result.structured_content, ensure_ascii=False)
    if hasattr(result, "content"):
        parts = [getattr(item, "text", str(item)) for item in result.content]
        return "\n".join(parts)
    return str(result)


async def run_agent() -> None:
    """Run an interactive terminal chat loop powered by local Qwen2.5 7B + Octopus MCP."""
    loop = asyncio.get_running_loop()

    async with Client(OCTOPUS_URL) as mcp:
        tools = await mcp.list_tools()

        def _mcp_executor(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
            fut = asyncio.run_coroutine_threadsafe(mcp.call_tool(tool_name, args), loop)
            raw = fut.result(timeout=20.0)
            if hasattr(raw, "structured_content") and raw.structured_content is not None:
                return dict(raw.structured_content)
            return {"ok": True, "output": get_text(raw)}

        agent = OllamaOctopusAgent(
            model=MODEL,
            ollama_url=OLLAMA_URL,
            mcp_executor=_mcp_executor,
        )

        print(f"Connected to Octopus MCP: {OCTOPUS_URL} ({len(tools)} server tools)")
        print(f"Using Ollama model: {MODEL} @ {OLLAMA_URL}")
        print("Type 'exit' to quit.\n")

        while True:
            query = await loop.run_in_executor(None, lambda: input("YOU: ").strip())
            if query.lower() in {"exit", "quit"}:
                break
            if not query:
                continue

            res = await loop.run_in_executor(
                None,
                lambda: agent.ask(
                    query,
                    on_tool_call=lambda name, args: print(
                        f"\n[OCTOPUS TOOL] {name}\n{json.dumps(args, indent=2)}"
                    ),
                    on_tool_result=lambda _name, out: print(
                        f"[TOOL RESULT] {json.dumps(out, ensure_ascii=False)[:400]}"
                    ),
                ),
            )
            print(f"\nOCTOPUS AI: {res['reply']}\n")


if __name__ == "__main__":
    asyncio.run(run_agent())
