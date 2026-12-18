"""Speech in (Groq Whisper) and out (edge-tts, pyttsx3 fallback).

Privacy: the mic is only recorded after a wake event, and only that
command clip is sent to Groq for transcription. Clap/wake detection is
100% local.
"""
from __future__ import annotations

import asyncio
import io
import threading
import wave

from .config import Config

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
SAMPLE_RATE = 16000


def record_until_silence(max_s: float = 12.0, silence_s: float = 1.2,
                         level_cb=None) -> bytes:
    """Record mic audio until trailing silence; returns WAV bytes."""
    import numpy as np
    import sounddevice as sd

    frames: list = []
    quiet_for = 0.0
    block = int(SAMPLE_RATE * 0.05)  # 50ms blocks
    heard_speech = False
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                        dtype="float32") as stream:
        elapsed = 0.0
        while elapsed < max_s:
            data, _ = stream.read(block)
            frames.append(data.copy())
            elapsed += 0.05
            peak = float(abs(data).max()) if len(data) else 0.0
            if level_cb:
                level_cb(peak)
            if peak > 0.04:
                heard_speech = True
                quiet_for = 0.0
            elif heard_speech:
                quiet_for += 0.05
                if quiet_for >= silence_s:
                    break
            elif elapsed >= 6.0:
                break  # nobody spoke; don't record 12s of silence
    audio = np.concatenate(frames) if frames else np.zeros(0, dtype="float32")
    pcm = (audio.clip(-1, 1) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def transcribe(config: Config, wav_bytes: bytes, poster=None) -> str:
    if not config.groq_api_key:
        return ""
    if poster is None:
        import requests
        poster = requests.post
    data = {"model": config.whisper_model}
    if config.whisper_language:  # "" = Whisper auto-detects (Bangla ok)
        data["language"] = config.whisper_language
    try:
        resp = poster(
            GROQ_STT_URL,
            headers={"Authorization": f"Bearer {config.groq_api_key}"},
            files={"file": ("command.wav", wav_bytes, "audio/wav")},
            data=data,
            timeout=60)
    except Exception as e:
        print(f"[auratron] transcription unreachable: {e}")
        return ""
    if resp.status_code != 200:
        print(f"[auratron] transcription failed: HTTP {resp.status_code}")
        return ""
    try:
        return resp.json().get("text", "").strip()
    except Exception:
        return ""


class Speaker:
    """TTS with barge-in support: stop() cuts speech immediately."""

    def __init__(self, config: Config):
        self.config = config
        self._stop = threading.Event()
        self.speaking = False

    def stop(self) -> None:
        self._stop.set()
        try:
            import pygame  # type: ignore
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass

    def speak(self, text: str) -> None:
        if not text.strip():
            return
        self._stop.clear()
        self.speaking = True
        try:
            if self.config.tts_engine == "edge" and self._speak_edge(text):
                return
            self._speak_pyttsx3(text)
        finally:
            self.speaking = False

    def _speak_edge(self, text: str) -> bool:
        try:
            import edge_tts  # type: ignore
            import pygame  # type: ignore
        except ImportError:
            return False
        try:
            async def synth() -> bytes:
                buf = io.BytesIO()
                comm = edge_tts.Communicate(text, self.config.tts_voice)
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        buf.write(chunk["data"])
                return buf.getvalue()

            mp3 = asyncio.run(synth())
            if self._stop.is_set() or not mp3:
                return True  # barged-in during synthesis; don't start talking
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(io.BytesIO(mp3))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy() and not self._stop.is_set():
                pygame.time.wait(50)
            return True
        except Exception:
            return False  # offline / service hiccup -> pyttsx3 fallback

    def _speak_pyttsx3(self, text: str) -> None:
        try:
            import pyttsx3  # type: ignore
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception:
            print(f"[babygirl] {text}")  # last resort: console
