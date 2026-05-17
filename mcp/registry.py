from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Type
from pydantic import BaseModel


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str   
    input_model: Type[BaseModel]
    output_model: Optional[Type[BaseModel]]
    handler: Callable[[BaseModel, Any], Dict[str, Any]]  


TOOLS: Dict[str, ToolSpec] = {}


def register_tool(
    *,
    name: str,
    description: str,
    input_model: Type[BaseModel],
    output_model: Optional[Type[BaseModel]] = None,
):
    def deco(fn: Callable[[BaseModel, Any], Dict[str, Any]]):
        if name in TOOLS:
            raise RuntimeError(f"Tool already registered: {name}")
        TOOLS[name] = ToolSpec(
            name=name,
            description=description,
            input_model=input_model,
            output_model=output_model,
            handler=fn,
        )
        return fn

    return deco
