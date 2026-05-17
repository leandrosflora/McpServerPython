from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..errors import forbidden


@dataclass(frozen=True)
class Principal:
    subject: str
    raw_token: str


def authenticate(authorization: Optional[str]) -> Principal:
    # DEV: accept any Bearer token. In produção: validate JWT (Azure AD) + map roles/claims.
    if not authorization:
        # allow unauthenticated for local dev
        return Principal(subject="anonymous", raw_token="")
    if not authorization.startswith("Bearer "):
        raise forbidden("Authorization inválido (esperado Bearer)")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise forbidden("Token vazio")
    return Principal(subject="bearer", raw_token=token)
