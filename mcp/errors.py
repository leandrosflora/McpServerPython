from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class MCPToolException(Exception):
    code: str
    message: str
    retriable: bool = False
    details: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retriable": self.retriable,
            "details": self.details or {},
        }


def bad_request(message: str, *, details: Optional[Dict[str, Any]] = None) -> MCPToolException:
    return MCPToolException(code="BAD_REQUEST", message=message, retriable=False, details=details)


def forbidden(message: str, *, details: Optional[Dict[str, Any]] = None) -> MCPToolException:
    return MCPToolException(code="FORBIDDEN", message=message, retriable=False, details=details)


def conflict(message: str, *, details: Optional[Dict[str, Any]] = None) -> MCPToolException:
    return MCPToolException(code="CONFLICT", message=message, retriable=False, details=details)


def upstream_unavailable(message: str, *, retriable: bool = True, details: Optional[Dict[str, Any]] = None) -> MCPToolException:
    return MCPToolException(code="UPSTREAM_UNAVAILABLE", message=message, retriable=retriable, details=details)


def upstream_error(message: str, *, status_code: int, retriable: bool = True, details: Optional[Dict[str, Any]] = None) -> MCPToolException:
    d = {"status_code": status_code}
    if details:
        d.update(details)
    return MCPToolException(code="UPSTREAM_ERROR", message=message, retriable=retriable, details=d)
