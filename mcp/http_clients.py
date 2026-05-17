from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from .errors import upstream_error, upstream_unavailable


@dataclass
class ServiceConfig:
    base_url: str
    verify_ssl: bool
    timeout: float
    auth_path: str
    client_id: str
    client_secret: str


class TokenClient:
    """
    Cliente com cache de token para endpoints /api/auth/token (DEV).
    - Busca token quando necessário
    - Revalida em 401 (1 retry)
    """
    def __init__(self, config: ServiceConfig):
        self.config = config
        self._token: Optional[str] = None

    def _fetch_token(self) -> str:
        url = f"{self.config.base_url}{self.config.auth_path}"
        payload = {"clientId": self.config.client_id, "clientSecret": self.config.client_secret}
        try:
            with httpx.Client(verify=self.config.verify_ssl, timeout=self.config.timeout) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                data = r.json()
                token = data.get("accessToken") or data.get("token") or data.get("access_token")
                if not token:
                    raise upstream_error("Auth não retornou token", status_code=r.status_code, retriable=True, details={"service": self.config.base_url})
                self._token = token
                return token
        except httpx.HTTPStatusError as e:
            raise upstream_error("Erro ao autenticar no serviço", status_code=e.response.status_code, retriable=True, details={"service": self.config.base_url})
        except Exception as e:
            raise upstream_unavailable(f"Auth indisponível: {str(e)}", retriable=True, details={"service": self.config.base_url})

    def token(self) -> str:
        return self._token or self._fetch_token()

    def refresh(self) -> str:
        return self._fetch_token()

    def headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.token()}", "Content-Type": "application/json"}


def load_service_config(prefix: str, default_base_url: str) -> ServiceConfig:
    base_url = os.getenv(f"{prefix}_BASE_URL", default_base_url).rstrip("/")
    verify_ssl = os.getenv(f"{prefix}_VERIFY_SSL", "false").lower() == "true"
    timeout = float(os.getenv(f"{prefix}_TIMEOUT", "10"))
    auth_path = os.getenv(f"{prefix}_AUTH_PATH", "/api/auth/token")
    client_id = os.getenv(f"{prefix}_CLIENT_ID", "mcp")
    client_secret = os.getenv(f"{prefix}_CLIENT_SECRET", "mcp-secret")
    return ServiceConfig(
        base_url=base_url,
        verify_ssl=verify_ssl,
        timeout=timeout,
        auth_path=auth_path,
        client_id=client_id,
        client_secret=client_secret,
    )
