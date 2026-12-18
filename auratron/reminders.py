"""Local reminders/timers, persisted to reminders.json (gitignored).

Pure logic + JSON file; the app polls due() from a thread and speaks.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Reminder:
    id: str
    text: str
    due_at: float  # epoch seconds


class ReminderStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._items: list[Reminder] = self._load()

    def _load(self) -> list[Reminder]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [Reminder(str(d["id"]), str(d["text"]), float(d["due_at"]))
                    for d in data if isinstance(d, dict)]
        except Exception:
            return []

    def _save(self) -> None:
        try:
            self.path.write_text(
                json.dumps([asdict(r) for r in self._items], indent=1),
                encoding="utf-8")
        except OSError:
            pass

    def add(self, text: str, minutes: float, now: float | None = None) -> Reminder:
        now = time.time() if now is None else now
        r = Reminder(uuid.uuid4().hex[:8], text.strip(), now + minutes * 60)
        with self._lock:
            self._items.append(r)
            self._save()
        return r

    def list(self) -> list[Reminder]:
        with self._lock:
            return sorted(self._items, key=lambda r: r.due_at)

    def cancel(self, reminder_id: str) -> bool:
        with self._lock:
            before = len(self._items)
            self._items = [r for r in self._items if r.id != reminder_id]
            if len(self._items) != before:
                self._save()
                return True
            return False

    def due(self, now: float | None = None) -> list[Reminder]:
        """Pop and return reminders whose time has come."""
        now = time.time() if now is None else now
        with self._lock:
            ready = [r for r in self._items if r.due_at <= now]
            if ready:
                self._items = [r for r in self._items if r.due_at > now]
                self._save()
            return ready
