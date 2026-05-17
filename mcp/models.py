from __future__ import annotations

import time
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class MCPContext(BaseModel):
    correlationId: str = Field(..., min_length=6)
    channel: str = Field(..., description="app|web|whatsapp|agencia")
    subject: Optional[str] = None


class MCPCall(BaseModel):
    tool: str
    input: Dict[str, Any] = Field(default_factory=dict)
    context: MCPContext


class ToolError(BaseModel):
    code: str
    message: str
    retriable: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)


class ToolTrace(BaseModel):
    correlationId: str
    tool: str
    startedAt: float
    durationMs: int


class ToolResponse(BaseModel):
    ok: bool
    output: Optional[Dict[str, Any]] = None
    error: Optional[ToolError] = None
    trace: ToolTrace

    @staticmethod
    def ok_response(*, correlation_id: str, tool: str, started_at: float, output: Dict[str, Any]) -> "ToolResponse":
        return ToolResponse(
            ok=True,
            output=output,
            trace=ToolTrace(
                correlationId=correlation_id,
                tool=tool,
                startedAt=started_at,
                durationMs=int((time.time() - started_at) * 1000),
            ),
        )

    @staticmethod
    def err_response(*, correlation_id: str, tool: str, started_at: float, error: ToolError) -> "ToolResponse":
        return ToolResponse(
            ok=False,
            error=error,
            trace=ToolTrace(
                correlationId=correlation_id,
                tool=tool,
                startedAt=started_at,
                durationMs=int((time.time() - started_at) * 1000),
            ),
        )
