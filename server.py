from __future__ import annotations

import time
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header
from pydantic import ValidationError

from mcp.errors import MCPToolException
from mcp.http_clients import TokenClient, load_service_config
from mcp.models import MCPCall, ToolError, ToolResponse
from mcp.observability import log_event, setup_logging
from mcp.policies.auth import authenticate
from mcp.policies.idempotency import IdempotencyStore
from mcp.registry import TOOLS
from mcp.runtime import RequestContext, Runtime, Services
from fastapi import APIRouter 

# registra tools
from mcp import tools  # noqa: F401


setup_logging()
app = FastAPI(title="Consignado MCP Local (Harnessed)")

# =========================
# In-memory stores (DEV)
# Em produção: Redis/Dynamo
# =========================
SESSION: Dict[str, Dict[str, Any]] = {}       # correlationId -> state
IDEMPOTENCY = IdempotencyStore()

# =========================
# Service clients (Token + config)
# =========================
clientes_auth = TokenClient(load_service_config("CLIENTES", "https://localhost:7287"))
eleg_auth = TokenClient(load_service_config("ELEG", "https://localhost:7184"))
sim_auth = TokenClient(load_service_config("SIM", "https://localhost:7173"))
form_auth = TokenClient(load_service_config("FORM", "https://localhost:7131"))

runtime = Runtime(
    session=SESSION,
    idempotency=IDEMPOTENCY,
    services=Services(
        clientes_auth=clientes_auth,
        eleg_auth=eleg_auth,
        sim_auth=sim_auth,
        form_auth=form_auth,
    ),
)


def _tool_error_from_exception(e: Exception) -> ToolError:
    if isinstance(e, MCPToolException):
        d = e.to_dict()
        return ToolError(code=d["code"], message=d["message"], retriable=d["retriable"], details=d.get("details") or {})
    if isinstance(e, ValidationError):
        return ToolError(code="VALIDATION_ERROR", message="Input inválido para a tool", retriable=False, details={"errors": e.errors()})
    return ToolError(code="INTERNAL_ERROR", message=str(e), retriable=True, details={})
 

@app.get("/healthz")
def healthz():
    return {"ok": True}

@app.get("/tools")
def list_tools():
    return {
        "count": len(TOOLS),
        "tools": [
            {
                "name": spec.name,
                "description": spec.description,
                "input_schema": spec.input_model.model_json_schema(),
                "output_schema": spec.output_model.model_json_schema() if spec.output_model else None,
            }
            for spec in TOOLS.values()
        ],
    } 

@app.post("/call")
def call_tool(call: MCPCall, authorization: Optional[str] = Header(default=None)):
    started = time.time()

    principal = authenticate(authorization)
    tool = call.tool

    log_event("tool.request", {"tool": tool, "context": call.context.model_dump(), "input": call.input, "principal": principal.subject})

    spec = TOOLS.get(tool)
    if not spec:
        resp = ToolResponse.err_response(
            correlation_id=call.context.correlationId,
            tool=tool,
            started_at=started,
            error=ToolError(code="UNKNOWN_TOOL", message=f"Tool não registrada: {tool}", retriable=False, details={}),
        )
        log_event("tool.response", resp.model_dump())
        return resp.model_dump()

    try:
        validated_inp = spec.input_model.model_validate(call.input or {})
        ctx = RequestContext(mcp=call.context, principal=principal, runtime=runtime)
        output = spec.handler(validated_inp, ctx)

        # valida output se houver modelo
        if spec.output_model is not None:
            spec.output_model.model_validate(output)

        resp = ToolResponse.ok_response(
            correlation_id=call.context.correlationId,
            tool=tool,
            started_at=started,
            output=output,
        )
        log_event("tool.response", resp.model_dump())
        return resp.model_dump()

    except Exception as e:
        err = _tool_error_from_exception(e)
        resp = ToolResponse.err_response(
            correlation_id=call.context.correlationId,
            tool=tool,
            started_at=started,
            error=err,
        )
        log_event("tool.response", resp.model_dump())
        return resp.model_dump()
