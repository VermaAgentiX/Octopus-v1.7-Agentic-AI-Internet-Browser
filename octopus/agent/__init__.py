"""Local LLM agent integrations for Octopus Visual Intelligence."""

from octopus.agent.ollama_agent import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    OllamaOctopusAgent,
    build_compact_ollama_tools,
    list_local_ollama_models,
)

__all__ = [
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_URL",
    "OllamaOctopusAgent",
    "build_compact_ollama_tools",
    "list_local_ollama_models",
]
