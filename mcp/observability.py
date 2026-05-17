from __future__ import annotations

import json
import logging
from typing import Any, Dict

logger = logging.getLogger("mcp")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def redact_pii(obj: Any) -> Any:
    # DEV-level redaction: removes obvious keys.
    # In produção: usar policy central e mascarar CPF/telefone de verdade.
    if isinstance(obj, dict):
        redacted: Dict[str, Any] = {}
        for k, v in obj.items():
            lk = k.lower()
            if lk in {"cpf", "cpftoken", "telefone", "phone", "authorization", "token"}:
                redacted[k] = "***"
            else:
                redacted[k] = redact_pii(v)
        return redacted
    if isinstance(obj, list):
        return [redact_pii(x) for x in obj]
    return obj


def log_event(event: str, payload: Dict[str, Any]):
    logger.info(json.dumps({"event": event, **redact_pii(payload)}, ensure_ascii=False))
