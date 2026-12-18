"""Optional wake-word module (openWakeWord).

v1 default wake is double-clap; this is a clearly-marked optional extra.
Enable by: pip install -r requirements-optional.txt, then set
"wake_word_model" in config.json to an openWakeWord .onnx model path
(prebuilt models ship with the package; a custom "babygirl" model can be
trained free with openWakeWord's training notebook).
"""
from __future__ import annotations


class WakeWord:
    def __init__(self, model_path: str):
        self.available = False
        self._model = None
        if not model_path:
            return
        try:
            from openwakeword.model import Model  # type: ignore
            self._model = Model(wakeword_models=[model_path])
            self.available = True
        except Exception as e:
            print(f"[babygirl] wake word disabled ({e}); clap wake still works")

    def feed(self, pcm16_frame) -> bool:
        """Feed a 16kHz int16 numpy frame; True when the wake word fires."""
        if not self.available:
            return False
        scores = self._model.predict(pcm16_frame)
        return any(score > 0.5 for score in scores.values())
