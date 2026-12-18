"""Conversation memory: last N exchanges in memory.json (gitignored)."""
from __future__ import annotations

import json
import threading
from pathlib import Path


class MemoryStore:
    def __init__(self, path: Path, max_exchanges: int = 20):
        self.path = Path(path)
        self.max_exchanges = max(1, int(max_exchanges))
        self._lock = threading.Lock()
        self._exchanges: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            out = [{"user": str(d["user"]), "assistant": str(d["assistant"])}
                   for d in data if isinstance(d, dict)]
            return out[-self.max_exchanges:]
        except Exception:
            return []

    def _save(self) -> None:
        try:
            self.path.write_text(json.dumps(self._exchanges, indent=1),
                                 encoding="utf-8")
        except OSError:
            pass

    def exchanges(self) -> list[dict]:
        with self._lock:
            return list(self._exchanges)

    def add(self, user: str, assistant: str) -> None:
        with self._lock:
            self._exchanges.append({"user": user, "assistant": assistant})
            self._exchanges = self._exchanges[-self.max_exchanges:]
            self._save()

    def clear(self) -> None:
        with self._lock:
            self._exchanges = []
            self._save()

    def as_messages(self) -> list[dict]:
        msgs: list[dict] = []
        for e in self.exchanges():
            msgs.append({"role": "user", "content": e["user"]})
            msgs.append({"role": "assistant", "content": e["assistant"]})
        return msgs
