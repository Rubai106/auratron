"""PC tools the brain can call. Safety model:

- Read-only / reversible actions run immediately.
- Allowlisted commands only (no arbitrary shell), no shell=True anywhere.
- Destructive actions (delete, kill process, shutdown/restart) require an
  approval callback returning True. Default callback denies.
"""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus, urlparse

ApprovalFn = Callable[[str], bool]

# Friendly name -> Windows executable. Only these names, or an existing
# .exe/.lnk path the user configured, can be launched.
KNOWN_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "explorer": "explorer.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
    "vscode": "code.cmd",
    "code": "code.cmd",
    "terminal": "wt.exe",
    "spotify": "spotify.exe",
    "paint": "mspaint.exe",
    "settings": "ms-settings:",
}
APP_ALIASES = {
    "browser": "chrome", "google chrome": "chrome", "google": "chrome",
    "vs code": "vscode", "visual studio code": "vscode",
    "file explorer": "explorer", "files": "explorer",
    "calc": "calculator", "windows terminal": "terminal",
    "microsoft edge": "edge",
}
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

# Allowlisted commands: name -> argv. Arguments from the model are never
# spliced into these; parameterised ones validate their single argument.
ALLOWED_COMMANDS: dict[str, list[str]] = {
    "whoami": ["whoami"],
    "hostname": ["hostname"],
    "ipconfig": ["ipconfig"],
    "systeminfo": ["systeminfo"],
    "tasklist": ["tasklist"],
    "dir_home": ["cmd", "/c", "dir", str(Path.home())],
}

DESTRUCTIVE = {"delete_file", "kill_process", "shutdown", "restart"}


@dataclass
class ToolResult:
    ok: bool
    message: str


@dataclass
class PCTools:
    approve: ApprovalFn = lambda _desc: False
    dry_run: bool = False
    search_roots: list[str] = field(default_factory=lambda: [str(Path.home())])
    # Injectable for tests.
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run
    reminders: object = None       # ReminderStore, injected by app
    clipboard_get: Callable[[], str] | None = None   # injectable for tests
    clipboard_set: Callable[[str], None] | None = None
    opener: Callable[[str], object] = staticmethod(
        lambda target: os.startfile(target) if sys.platform == "win32"
        else webbrowser.open(target))

    # -- dispatch ---------------------------------------------------------
    def call(self, name: str, args: dict) -> ToolResult:
        fn = getattr(self, f"tool_{name}", None)
        if fn is None:
            return ToolResult(False, f"Unknown tool: {name}")
        if name in DESTRUCTIVE and not self.approve(
                f"{name} {args}"):
            return ToolResult(False, "Not approved by user; nothing done.")
        try:
            return fn(**args)
        except TypeError as e:
            return ToolResult(False, f"Bad arguments for {name}: {e}")
        except Exception as e:  # tool errors go back to the brain, not crash
            return ToolResult(False, f"{name} failed: {e}")

    # -- reversible actions ----------------------------------------------
    def _discover_apps(self) -> dict[str, Path]:
        """Every installed app with a Start Menu / Desktop shortcut."""
        roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
            Path.home() / "Desktop",
            Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
        ]
        found: dict[str, Path] = {}
        for root in roots:
            try:
                for lnk in root.rglob("*.lnk"):
                    found.setdefault(lnk.stem.strip().lower(), lnk)
            except Exception:
                continue
        return found

    def tool_open_app(self, name: str) -> ToolResult:
        key = APP_ALIASES.get(name.strip().lower(), name.strip().lower())
        target = KNOWN_APPS.get(key)
        if target is None:
            # Any installed app by name (Start Menu discovery), fuzzy match.
            # Never launch arbitrary paths the model invents.
            apps = self._discover_apps()
            hit = apps.get(key) or next(
                (v for k, v in apps.items() if key in k or k in key), None)
            if hit is None:
                return ToolResult(False, f"I couldn't find an installed app "
                                  f"called {name!r}.")
            if not self.dry_run:
                self.opener(str(hit))
            return ToolResult(True, f"Opened {hit.stem}.")
        if not self.dry_run:
            if target.startswith("ms-"):
                self.opener(target)
            elif key == "chrome":
                exe = next((c for c in CHROME_PATHS if Path(c).exists()),
                           "chrome.exe")
                subprocess.Popen([exe], shell=False)
            else:
                subprocess.Popen([target], shell=False)
        return ToolResult(True, f"Opened {name}.")

    def tool_open_folder(self, path: str) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_dir():
            return ToolResult(False, f"Folder not found: {path}")
        if not self.dry_run:
            self.opener(str(p))
        return ToolResult(True, f"Opened folder {p}.")

    def _find_file(self, name: str) -> Path | None:
        p = Path(name).expanduser()
        if p.is_file():
            return p
        hits = self.tool_search_files(name, limit=5)
        if hits.ok:
            first = hits.message.splitlines()[0]
            return Path(first)
        return None

    def tool_open_file(self, name: str) -> ToolResult:
        """Open any file by path or by name (searched across drives)."""
        f = self._find_file(name)
        if f is None:
            return ToolResult(False, f"Couldn't find a file called {name!r}.")
        if not self.dry_run:
            self.opener(str(f))
        return ToolResult(True, f"Opened {f}.")

    def tool_read_file(self, name: str) -> ToolResult:
        f = self._find_file(name)
        if f is None:
            return ToolResult(False, f"Couldn't find a file called {name!r}.")
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            return ToolResult(False, f"Can't read {f}: {e}")
        return ToolResult(True, f"{f}:\n{text[:4000]}")

    def tool_list_folder(self, path: str = "~") -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_dir():
            return ToolResult(False, f"Folder not found: {path}")
        items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
        lines = [f"{'[folder] ' if i.is_dir() else ''}{i.name}" for i in items[:60]]
        return ToolResult(True, f"{p} ({len(items)} items):\n" + "\n".join(lines))

    def tool_open_url(self, url: str) -> ToolResult:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return ToolResult(False, f"Refusing non-web URL: {url}")
        if not self.dry_run:
            webbrowser.open(url)
        return ToolResult(True, f"Opened {url}.")

    def tool_web_search(self, query: str) -> ToolResult:
        url = "https://www.google.com/search?q=" + quote_plus(query)
        if not self.dry_run:
            webbrowser.open(url)
        return ToolResult(True, f"Searching the web for {query!r}.")

    def tool_screenshot(self, filename: str = "auratron-screenshot.png") -> ToolResult:
        dest = Path.home() / "Pictures" / (Path(filename).name or "auratron-screenshot.png")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if self.dry_run:
            return ToolResult(True, f"Would save screenshot to {dest}.")
        try:
            import mss  # type: ignore
            with mss.mss() as sct:
                sct.shot(output=str(dest))
        except ImportError:
            from PIL import ImageGrab  # type: ignore
            ImageGrab.grab().save(dest)
        return ToolResult(True, f"Screenshot saved to {dest}.")

    def tool_media(self, action: str) -> ToolResult:
        keys = {"play_pause": "media_play_pause", "next": "media_next",
                "previous": "media_previous", "volume_up": "media_volume_up",
                "volume_down": "media_volume_down", "mute": "media_volume_mute"}
        if action not in keys:
            return ToolResult(False, f"Unknown media action {action!r}. "
                              f"Use one of: {', '.join(keys)}")
        if not self.dry_run:
            from pynput.keyboard import Controller, Key  # type: ignore
            kb = Controller()
            key = getattr(Key, keys[action])
            kb.press(key); kb.release(key)
        return ToolResult(True, f"Media: {action.replace('_', ' ')}.")

    def tool_run_command(self, name: str) -> ToolResult:
        argv = ALLOWED_COMMANDS.get(name)
        if argv is None:
            return ToolResult(False, f"Command {name!r} is not allowlisted. "
                              f"Allowed: {', '.join(sorted(ALLOWED_COMMANDS))}")
        if self.dry_run:
            return ToolResult(True, f"Would run: {' '.join(argv)}")
        proc = self.runner(argv, capture_output=True, text=True, timeout=30,
                           shell=False)
        out = (proc.stdout or proc.stderr or "").strip()
        return ToolResult(proc.returncode == 0, out[:2000] or "(no output)")

    def tool_search_files(self, query: str, limit: int = 15) -> ToolResult:
        if not query.strip():
            return ToolResult(False, "Empty search query.")
        limit = min(max(int(limit), 1), 50)
        q = query.lower()
        hits: list[str] = []
        skip = {"appdata", "$recycle.bin", "node_modules", ".git",
                "windows", "program files", "program files (x86)"}
        for root in self.search_roots:
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames
                               if d.lower() not in skip and not d.startswith(".")]
                try:
                    depth = Path(dirpath).relative_to(root).parts
                except ValueError:
                    depth = ()
                if len(depth) > 6:
                    dirnames[:] = []
                    continue
                for f in filenames:
                    if q in f.lower():
                        hits.append(str(Path(dirpath) / f))
                        if len(hits) >= limit:
                            return ToolResult(True, "\n".join(hits))
        return ToolResult(bool(hits), "\n".join(hits) or f"No files matching {query!r}.")

    def tool_handoff_to_muse(self, instruction: str) -> ToolResult:
        """Bridge to Muse (the personal agent). Muse has NO public API,
        so this cannot send the instruction automatically: it copies it to
        the clipboard and opens Muse; Rubai pastes/speaks it there."""
        copied = False
        if not self.dry_run:
            try:
                self._clip_set(instruction)
                copied = True
            except Exception:
                pass
            webbrowser.open("https://muse.ai")
        note = "copied to clipboard; paste it in Muse" if copied else \
            "open Muse and give it this instruction"
        return ToolResult(True, f"Handoff ready ({note}): {instruction}")


    # -- reminders / clipboard / system ----------------------------------
    def tool_set_reminder(self, minutes: float, text: str) -> ToolResult:
        if self.reminders is None:
            return ToolResult(False, "Reminders are not available.")
        try:
            mins = float(minutes)
        except (TypeError, ValueError):
            return ToolResult(False, "Give the delay in minutes, like 20.")
        if not (0 < mins <= 60 * 24 * 30):
            return ToolResult(False, "Reminder delay must be within a month.")
        if not str(text).strip():
            return ToolResult(False, "What should I remind you about?")
        r = self.reminders.add(str(text), mins)
        when = f"{mins:g} minute" + ("" if mins == 1 else "s")
        return ToolResult(True, f"Reminder set for {when}: {r.text} (id {r.id}).")

    def tool_list_reminders(self) -> ToolResult:
        if self.reminders is None:
            return ToolResult(False, "Reminders are not available.")
        items = self.reminders.list()
        if not items:
            return ToolResult(True, "No reminders set.")
        import time as _t
        lines = []
        for r in items:
            left = max(0, int((r.due_at - _t.time()) / 60))
            lines.append(f"{r.id}: in {left} min - {r.text}")
        return ToolResult(True, "\n".join(lines))

    def tool_cancel_reminder(self, reminder_id: str) -> ToolResult:
        if self.reminders is None:
            return ToolResult(False, "Reminders are not available.")
        ok = self.reminders.cancel(str(reminder_id))
        return ToolResult(ok, "Reminder cancelled." if ok
                          else f"No reminder with id {reminder_id}.")

    def _clip_get(self) -> str:
        if self.clipboard_get is not None:
            return self.clipboard_get()
        import pyperclip  # type: ignore
        return pyperclip.paste()

    def _clip_set(self, text: str) -> None:
        if self.clipboard_set is not None:
            self.clipboard_set(text)
            return
        import pyperclip  # type: ignore
        pyperclip.copy(text)

    def tool_read_clipboard(self) -> ToolResult:
        if self.dry_run and self.clipboard_get is None:
            return ToolResult(True, "Clipboard: (dry run)")
        try:
            text = self._clip_get() or ""
        except Exception as e:
            return ToolResult(False, f"Clipboard unavailable: {e}")
        return ToolResult(True, f"Clipboard: {text[:2000]}" if text.strip()
                          else "Clipboard is empty.")

    def tool_copy_to_clipboard(self, text: str) -> ToolResult:
        if not self.dry_run or self.clipboard_set is not None:
            try:
                self._clip_set(str(text))
            except Exception as e:
                return ToolResult(False, f"Clipboard unavailable: {e}")
        return ToolResult(True, "Copied to clipboard.")

    def tool_system_info(self) -> ToolResult:
        try:
            import psutil  # type: ignore
        except ImportError:
            return ToolResult(False, "psutil not installed; run install.bat "
                              "again to enable the system card.")
        try:
            cpu = psutil.cpu_percent(interval=0.2)
            ram = psutil.virtual_memory()
            disk = psutil.disk_usage(str(Path.home().anchor or "/"))
            lines = [f"CPU {cpu:.0f}%",
                     f"RAM {ram.percent:.0f}% of {ram.total / 1e9:.0f} GB",
                     f"Disk {disk.percent:.0f}% used, "
                     f"{disk.free / 1e9:.0f} GB free"]
            batt = psutil.sensors_battery() if hasattr(
                psutil, "sensors_battery") else None
            if batt is not None:
                lines.append(f"Battery {batt.percent:.0f}%"
                             + (" (charging)" if batt.power_plugged else ""))
            return ToolResult(True, "\n".join(lines))
        except Exception as e:
            return ToolResult(False, f"System info failed: {e}")

    # -- destructive (approval-gated in call()) ---------------------------
    def tool_delete_file(self, path: str) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"Not a file: {path}")
        if not self.dry_run:
            p.unlink()
        return ToolResult(True, f"Deleted {p}.")

    def tool_kill_process(self, image_name: str) -> ToolResult:
        if not image_name.lower().endswith(".exe") or "\\" in image_name \
                or "/" in image_name:
            return ToolResult(False, "Give a plain image name like notepad.exe")
        if not self.dry_run:
            proc = self.runner(["taskkill", "/IM", image_name],
                               capture_output=True, text=True, timeout=15,
                               shell=False)
            if proc.returncode != 0:
                return ToolResult(False, (proc.stderr or proc.stdout or
                                  f"Could not close {image_name}.").strip()[:500])
        return ToolResult(True, f"Asked Windows to close {image_name}.")

    def tool_shutdown(self) -> ToolResult:
        if not self.dry_run:
            self.runner(["shutdown", "/s", "/t", "30"], shell=False)
        return ToolResult(True, "Shutting down in 30 seconds. "
                          "Run 'shutdown /a' in a terminal to cancel.")

    def tool_restart(self) -> ToolResult:
        if not self.dry_run:
            self.runner(["shutdown", "/r", "/t", "30"], shell=False)
        return ToolResult(True, "Restarting in 30 seconds. "
                          "Run 'shutdown /a' in a terminal to cancel.")


# OpenAI-style tool schemas for the brain.
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "open_app", "description": "Open any installed app by name (browser, chrome, vscode, spotify, or any Start Menu app)",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "open_folder", "description": "Open a folder in Explorer",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "open_file", "description": "Open any file by name or path, searched across the whole PC",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "Read a text file by name or path and summarise/answer from it",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "list_folder", "description": "List what's inside a folder (default home)",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "open_url", "description": "Open an http(s) URL in the browser",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "web_search", "description": "Open a Google search",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "screenshot", "description": "Save a screenshot to Pictures",
        "parameters": {"type": "object", "properties": {
            "filename": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "media", "description": "Media keys / volume",
        "parameters": {"type": "object", "properties": {"action": {
            "type": "string", "enum": ["play_pause", "next", "previous",
            "volume_up", "volume_down", "mute"]}}, "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "run_command", "description": "Run an allowlisted diagnostic command",
        "parameters": {"type": "object", "properties": {"name": {
            "type": "string", "enum": sorted(ALLOWED_COMMANDS)}},
            "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "search_files", "description": "Find files by name across the whole PC (all drives)",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "handoff_to_muse",
        "description": "Hand a task to Muse (memory, GitHub, calendar, long "
                       "multi-step work). Opens Muse with the instruction "
                       "copied; user pastes it. Muse has no public API.",
        "parameters": {"type": "object", "properties": {
            "instruction": {"type": "string"}}, "required": ["instruction"]}}},

    {"type": "function", "function": {
        "name": "set_reminder",
        "description": "Set a spoken reminder/timer in N minutes",
        "parameters": {"type": "object", "properties": {
            "minutes": {"type": "number"}, "text": {"type": "string"}},
            "required": ["minutes", "text"]}}},
    {"type": "function", "function": {
        "name": "list_reminders", "description": "List pending reminders",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "cancel_reminder", "description": "Cancel a reminder by id",
        "parameters": {"type": "object", "properties": {
            "reminder_id": {"type": "string"}}, "required": ["reminder_id"]}}},
    {"type": "function", "function": {
        "name": "read_clipboard", "description": "Read clipboard text",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "copy_to_clipboard", "description": "Copy text to clipboard",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "system_info",
        "description": "CPU, RAM, disk and battery card",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "delete_file", "description": "Delete a file (needs user approval)",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "kill_process", "description": "Close an app by image name (needs approval)",
        "parameters": {"type": "object", "properties": {
            "image_name": {"type": "string"}}, "required": ["image_name"]}}},
    {"type": "function", "function": {
        "name": "shutdown", "description": "Shut down PC in 30s (needs approval)",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "restart", "description": "Restart PC in 30s (needs approval)",
        "parameters": {"type": "object", "properties": {}}}},
]
