import json
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


class RawPayloadRepository(ABC):
    @abstractmethod
    def save(
        self,
        *,
        provider_key: str,
        operation: str,
        payload: Any,
        request: dict[str, Any] | None = None,
    ) -> str | None:
        raise NotImplementedError


class FileRawPayloadRepository(RawPayloadRepository):
    def __init__(self, base_dir: Path, enabled: bool = True) -> None:
        self._base_dir = base_dir
        self._enabled = enabled

    def save(
        self,
        *,
        provider_key: str,
        operation: str,
        payload: Any,
        request: dict[str, Any] | None = None,
    ) -> str | None:
        if not self._enabled:
            return None

        self._base_dir.mkdir(parents=True, exist_ok=True)
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        path = self._base_dir / f"{provider_key}-{today}.jsonl"
        record_id = str(uuid4())
        record = {
            "id": record_id,
            "provider_key": provider_key,
            "operation": operation,
            "request": request or {},
            "payload": payload,
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        return f"{path.as_posix()}#{record_id}"
