from __future__ import annotations

from typing import Any, Dict, Optional


class IdempotencyStore:
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        return self._store.get(key)

    def put(self, key: str, value: Dict[str, Any]) -> None:
        self._store[key] = value
