from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

from .http_clients import TokenClient
from .models import MCPContext
from .policies.auth import Principal
from .policies.idempotency import IdempotencyStore


@dataclass
class Services:
    clientes_auth: TokenClient
    eleg_auth: TokenClient
    sim_auth: TokenClient
    form_auth: TokenClient


@dataclass
class Runtime:
    session: Dict[str, Dict[str, Any]]          # correlationId -> session dict
    idempotency: IdempotencyStore
    services: Services


@dataclass
class RequestContext:
    mcp: MCPContext
    principal: Principal
    runtime: Runtime

    @property
    def correlation_id(self) -> str:
        return self.mcp.correlationId

    def sess(self) -> Dict[str, Any]:
        return self.runtime.session.setdefault(self.correlation_id, {})
