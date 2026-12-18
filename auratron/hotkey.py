"""Push-to-talk global hotkey (default Ctrl+Alt+Space) for noisy rooms.

Config-gated and graceful: if pynput or the combo is unavailable, clap
wake still works and start() simply returns False.
"""
from __future__ import annotations

from typing import Callable


class HotkeyListener:
    def __init__(self, combo: str, callback: Callable[[], None]):
        self.combo = combo or "<ctrl>+<alt>+<space>"
        self.callback = callback
        self._listener = None

    def start(self) -> bool:
        try:
            from pynput import keyboard  # type: ignore
            self._listener = keyboard.GlobalHotKeys(
                {self.combo: self.callback})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception as e:
            print(f"[auratron] hotkey unavailable ({e}); clap wake still on")
            self._listener = None
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
