"""Internal tool-call orchestration for pipeline stages."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from app.core import LOGGER


class ToolRegistry:
    """Simple named tool registry with explicit call interface."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}

    def register(self, name: str, fn: Callable[..., Any]) -> None:
        self._tools[name] = fn

    def call(self, name: str, **kwargs: Any) -> Any:
        if name not in self._tools:
            raise ValueError(f"Tool '{name}' is not registered.")
        LOGGER.info("Tool call: %s args=%s", name, sorted(kwargs.keys()))
        result = self._tools[name](**kwargs)
        LOGGER.info("Tool done: %s", name)
        return result


def normalize_path_arg(value: Any) -> Path:
    """Converts path-like tool args to Path."""
    if isinstance(value, Path):
        return value
    return Path(str(value))
