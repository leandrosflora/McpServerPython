from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Optional


class IdempotencyStore:
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        value = self._store.get(key)
        return deepcopy(value) if value is not None else None

    def put(self, key: str, value: Dict[str, Any]) -> None:
        self._store[key] = deepcopy(value)
