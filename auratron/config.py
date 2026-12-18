"""Configuration: config.json next to the app, secrets only from env."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Packaged as Auratron.exe (PyInstaller): config.json lives next to the exe,
# not in the temp extraction folder. Normal run: repo root.
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"


@dataclass
class Config:
    # Brain (Groq free tier, OpenAI-compatible). Model names change on
    # Groq's side; if calls 404, check console.groq.com for current ids.
    groq_model: str = "openai/gpt-oss-120b"  # llama-3.3-70b retired from free tier Aug 2026
    whisper_model: str = "whisper-large-v3-turbo"
    whisper_language: str = ""          # "" = auto-detect (Bangla works); or "bn"/"en"
    # Voice
    tts_engine: str = "edge"            # "edge" (online, nicer) or "pyttsx3" (offline)
    tts_voice: str = "en-US-AriaNeural"  # Bangla option: "bn-BD-NabanitaNeural"
    # Wake
    clap_threshold: float = 0.35
    wake_word_model: str = ""           # optional openWakeWord .onnx path
    hotkey_enabled: bool = True         # push-to-talk fallback for noisy rooms
    hotkey: str = "<ctrl>+<alt>+<space>"
    memory_enabled: bool = True         # last exchanges in memory.json (local)
    memory_turns: int = 20
    # Behaviour
    owner_name: str = "Rubai"
    hud_seconds: float = 30.0
    search_roots: list[str] = field(default_factory=lambda: [
        str(Path.home())] + [f"{d}:\\" for d in "DEFG"
                             if Path(f"{d}:\\").exists()])

    @property
    def groq_api_key(self) -> str:
        # Never stored in config.json or the repo.
        return os.environ.get("GROQ_API_KEY", "")

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        cfg = cls()
        if not path.exists():
            return cfg
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"[auratron] ignoring bad config.json ({e}); using defaults")
            return cfg
        if not isinstance(data, dict):
            return cfg
        for k, v in data.items():
            if k not in cls.__dataclass_fields__ or k == "search_roots":
                continue
            default = getattr(cfg, k)
            # Only accept values of the expected type (bool is not a float here).
            if isinstance(default, bool) and isinstance(v, bool):
                setattr(cfg, k, v)
            elif isinstance(default, float) and isinstance(v, (int, float)) \
                    and not isinstance(v, bool):
                setattr(cfg, k, float(v))
            elif isinstance(default, int) and isinstance(v, int) \
                    and not isinstance(v, bool):
                setattr(cfg, k, v)
            elif isinstance(default, str) and isinstance(v, str):
                setattr(cfg, k, v)
        roots = data.get("search_roots")
        if isinstance(roots, list) and all(isinstance(r, str) for r in roots) and roots:
            cfg.search_roots = roots
        cfg.clap_threshold = min(max(cfg.clap_threshold, 0.05), 0.95)
        cfg.hud_seconds = min(max(cfg.hud_seconds, 1.0), 120.0)
        cfg.memory_turns = min(max(cfg.memory_turns, 1), 100)
        if cfg.tts_engine not in {"edge", "pyttsx3"}:
            cfg.tts_engine = "edge"
        return cfg
