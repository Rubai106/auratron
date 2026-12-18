"""Brain: Groq (free tier, OpenAI-compatible) with tool-calling.

Honesty note: Muse, Rubai's personal agent, has NO public API, so this
shell cannot use Muse as its brain. Groq handles local PC commands;
anything needing Muse's memory/GitHub/calendar/long-horizon work goes
through the handoff_to_muse tool (opens Muse, instruction on clipboard).
"""
from __future__ import annotations

import json

from .config import Config
from .tools import TOOL_SCHEMAS, PCTools

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are babygirl, {owner}'s Jarvis-style assistant living on his Windows PC.
Speak briefly and warmly; replies are read aloud, so keep them under 3 sentences
unless listing results. Use tools for PC actions instead of describing them.
For anything needing long-term memory, GitHub work, calendar, research, or
multi-step projects, call handoff_to_muse with a clear instruction instead of
attempting it yourself. Never claim an action succeeded unless the tool result
says so. Destructive actions need approval; if refused, accept it gracefully."""


class Brain:
    def __init__(self, config: Config, tools: PCTools):
        self.config = config
        self.tools = tools
        self.history: list[dict] = [{
            "role": "system",
            "content": SYSTEM_PROMPT.format(owner=config.owner_name)}]

    def ask(self, text: str, max_tool_steps: int = 5) -> str:
        if not self.config.groq_api_key:
            return self._offline_fallback(text)
        import requests  # local import: app still starts without it

        self.history.append({"role": "user", "content": text})
        for _ in range(max_tool_steps):
            resp = requests.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {self.config.groq_api_key}"},
                json={"model": self.config.groq_model,
                      "messages": self.history,
                      "tools": TOOL_SCHEMAS,
                      "tool_choice": "auto",
                      "temperature": 0.4},
                timeout=60)
            if resp.status_code == 429:
                return ("Groq free-tier limit hit for now, "
                        f"{self.config.owner_name}. Try again in a bit.")
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            self.history.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return (msg.get("content") or "").strip() or "Done."
            for call in calls:
                fn = call["function"]
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = self.tools.call(fn["name"], args)
                self.history.append({
                    "role": "tool", "tool_call_id": call["id"],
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
