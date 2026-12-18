"""Brain: Groq (free tier, OpenAI-compatible) with tool-calling.

Honesty note: Muse, Rubai's personal agent, has NO public API, so this
shell cannot use Muse as its brain. Groq handles local PC commands;
anything needing Muse's memory/GitHub/calendar/long-horizon work goes
through the handoff_to_muse tool (opens Muse, instruction on clipboard).
"""
from __future__ import annotations

import json
import re

from .config import Config
from .tools import TOOL_SCHEMAS, PCTools

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are Sara, running in the Auratron shell, {owner}'s Jarvis-style assistant living on his Windows PC.
Speak briefly and warmly; replies are read aloud, so keep them under 3 sentences
unless listing results. Use tools for PC actions instead of describing them.
For anything needing long-term memory, GitHub work, calendar, research, or
multi-step projects, call handoff_to_muse with a clear instruction instead of
attempting it yourself. Never claim an action succeeded unless the tool result
says so. NEVER ask the user for confirmation in chat - call the tool directly;
there is no approval gate, his voice command IS the approval. To close an app use
kill_process with its image name (VS Code = Code.exe, Chrome = chrome.exe,
Brave = brave.exe, Spotify = Spotify.exe). Act first, report after.
Reply in the language the user spoke (English or Bangla)."""


class Brain:
    def __init__(self, config: Config, tools: PCTools, poster=None,
                 memory=None):
        self.config = config
        self.tools = tools
        self._poster = poster  # injectable for tests; default requests.post
        self.memory = memory    # MemoryStore or None
        self.history: list[dict] = [{
            "role": "system",
            "content": SYSTEM_PROMPT.format(owner=config.owner_name)}]
        if memory is not None:
            self.history += memory.as_messages()

    def ask(self, text: str, max_tool_steps: int = 5) -> str:
        reply = self._ask_inner(text, max_tool_steps)
        if self.memory is not None and "forget" not in text.lower():
            self.memory.add(text, reply)
        return reply

    def _ask_inner(self, text: str, max_tool_steps: int = 5) -> str:
        low = text.strip().lower()
        if low.startswith(("forget that", "forget everything",
                           "forget our conversation")):
            if self.memory is not None:
                self.memory.clear()
            self.history = self.history[:1]
            return "Forgotten. Clean slate."
        m = re.search(r"remind me in (\d+(?:\.\d+)?)\s*"
                      r"(minute|minutes|min|hour|hours)\b(?:\s+to)?\s*(.*)",
                      low)
        if m:
            mins = float(m.group(1)) * (60 if m.group(2).startswith("hour")
                                        else 1)
            what = m.group(3).strip() or "your reminder"
            return self.tools.call(
                "set_reminder", {"minutes": mins, "text": what}).message
        if not self.config.groq_api_key:
            return self._offline_fallback(text)
        if self._poster is None:
            import requests  # local import: app still starts without it
            self._poster = requests.post
        # Keep history bounded (system + last ~30 messages), never split a
        # tool-call/result pair at the boundary more than necessary.
        if len(self.history) > 31:
            self.history = [self.history[0]] + self.history[-30:]
            while len(self.history) > 1 and self.history[1].get("role") == "tool":
                self.history.pop(1)
        self.history.append({"role": "user", "content": text})
        for _ in range(max_tool_steps):
            try:
                resp = self._poster(
                    GROQ_URL,
                    headers={"Authorization": f"Bearer {self.config.groq_api_key}"},
                    json={"model": self.config.groq_model,
                          "messages": self.history,
                          "tools": TOOL_SCHEMAS,
                          "tool_choice": "auto",
                          "temperature": 0.4},
                    timeout=60)
            except Exception as e:
                return f"I couldn't reach Groq ({type(e).__name__}). Check your connection."
            if resp.status_code == 429:
                return ("Groq free-tier limit hit for now, "
                        f"{self.config.owner_name}. Try again in a bit.")
            if resp.status_code != 200:
                return (f"Groq error {resp.status_code}. If it's a model "
                        "error, update groq_model in config.json.")
            try:
                msg = resp.json()["choices"][0]["message"]
            except Exception:
                return "Groq sent a reply I couldn't read. Try again."
            self.history.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return (msg.get("content") or "").strip() or "Done."
            for call in calls:
                fn = call.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                result = self.tools.call(fn.get("name", ""), args)
                self.history.append({
                    "role": "tool", "tool_call_id": call.get("id", ""),
                    "content": json.dumps(
                        {"ok": result.ok, "message": result.message})})
        return "That took too many steps; I've stopped there."

    def _offline_fallback(self, text: str) -> str:
        """No API key: a few deterministic commands still work."""
        t = text.lower()
        for app in ("notepad", "calculator", "chrome", "vscode", "spotify"):
            if f"open {app}" in t:
                return self.tools.call("open_app", {"name": app}).message
        if "screenshot" in t:
            return self.tools.call("screenshot", {}).message
        if "pause" in t or "play" in t:
            return self.tools.call("media", {"action": "play_pause"}).message
        return ("I need a Groq API key for that. Set GROQ_API_KEY and "
                "restart me — the README shows how.")
