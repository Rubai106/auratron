"""Configuration: config.json next to the app, secrets only from env."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"


@dataclass
class Config:
    # Brain (Groq free tier, OpenAI-compatible). Model names change on
    # Groq's side; if calls 404, check console.groq.com for current ids.
    groq_model: str = "llama-3.3-70b-versatile"
    whisper_model: str = "whisper-large-v3-turbo"
    # Voice
    tts_engine: str = "edge"            # "edge" (online, nicer) or "pyttsx3" (offline)
    tts_voice: str = "en-US-AriaNeural"
    # Wake
    clap_threshold: float = 0.35
    wake_word_model: str = ""           # optional openWakeWord .onnx path
    # Behaviour
    owner_name: str = "Rubai"
    hud_seconds: float = 14.0
    search_roots: list[str] = field(
        default_factory=lambda: [str(Path.home())])

    @property
    def groq_api_key(self) -> str:
        # Never stored in config.json or the repo.
        return os.environ.get("GROQ_API_KEY", "")

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            known = {f for f in cls.__dataclass_fields__}
            return cls(**{k: v for k, v in data.items() if k in known})
        return cls()
