"""App core: mic loop -> clap/wake -> record -> STT -> brain -> TTS + HUD."""
from __future__ import annotations

import sys
import threading
import time

from .brain import Brain
from .clap import ClapConfig, ClapDetector, ClapEvent
from .config import ROOT, Config
from .hotkey import HotkeyListener
from .memory import MemoryStore
from .reminders import ReminderStore
from .speech import Speaker, record_until_silence, transcribe
from .tools import PCTools
from .wakeword import WakeWord


class Jarvis:
    def __init__(self, config: Config):
        self.config = config
        self.detector = ClapDetector(
            ClapConfig(absolute_threshold=config.clap_threshold))
        self.wakeword = WakeWord(config.wake_word_model)
        self.speaker = Speaker(config)
        self.reminders = ReminderStore(ROOT / "reminders.json")
        self.tools = PCTools(approve=self._approve,
                             search_roots=config.search_roots,
                             reminders=self.reminders)
        memory = (MemoryStore(ROOT / "memory.json", config.memory_turns)
                  if config.memory_enabled else None)
        self.brain = Brain(config, self.tools, memory=memory)
        self.hotkey = (HotkeyListener(
            config.hotkey,
            lambda: threading.Thread(target=self.converse,
                                     daemon=True).start())
            if config.hotkey_enabled else None)
        self.hud = None            # set in run() once Qt exists
        self.awake = False
        self._busy = threading.Lock()
        self._approval_event = threading.Event()
        self._approval_result = False
        self._approval_pending = False

    # -- approval gate (spoken + HUD card; clap = yes, timeout = no) -----
    def _approve(self, description: str) -> bool:
        self._emit_card("Approval needed",
                        f"{description}<br>Double-clap to approve, "
                        "wait 10s to refuse.")
        self.detector.set_speaking(True)
        try:
            self.speaker.speak(f"Approval needed: {description}. "
                               "Double clap to approve.")
        finally:
            self.detector.set_speaking(False)
        self._approval_event.clear()
        self._approval_result = False
        self._approval_pending = True
        try:
            self._approval_event.wait(timeout=10)
        finally:
            self._approval_pending = False
        return self._approval_result

    # -- HUD helpers (safe before HUD exists / from worker threads) ------
    def _emit(self, signal_name: str, *args):
        if self.hud is not None:
            getattr(self.hud, signal_name).emit(*args)

    def _emit_card(self, title: str, body: str):
        self._emit("sig_card", title, body.replace("\n", "<br>"))

    # -- conversation turn -------------------------------------------------
    def converse(self):
        if not self._busy.acquire(blocking=False):
            return
        try:
            self.awake = True
            self._emit("sig_show", "Listening")
            self.detector.set_speaking(True)
            try:
                self.speaker.speak(f"Yes, {self.config.owner_name}?")
            finally:
                self.detector.set_speaking(False)
            time.sleep(0.6)  # speaker echo cooldown
            last_reply = ""
            for turn in range(12):  # continuous conversation, no re-clap
                self._emit("sig_status", "Listening")
                wav = record_until_silence(
                    level_cb=lambda lvl: self._emit("sig_level", lvl))
                self._emit("sig_status", "Thinking")
                text = transcribe(self.config, wav)
                print(f"[auratron] heard: {text!r}", flush=True)
                if text and last_reply and (
                        text.lower().strip(" .!?") in last_reply.lower()
                        or last_reply.lower().strip(" .!?") in text.lower()):
                    print("[auratron] ignored own echo", flush=True)
                    break
                if not text:
                    if turn == 0:
                        self.speaker.speak("I didn't catch that.")
                    break  # silence = conversation over, back to clap wake
                if text.strip().lower().rstrip(".!") in (
                        "sleep", "stop", "go to sleep", "that's all",
                        "thats all", "bye", "goodbye"):
                    self.speaker.speak("Okay, going quiet.")
                    break
                self._emit("sig_line", f'"{text}"')
                reply = self.brain.ask(text)
                last_reply = reply
                print(f"[auratron] reply: {reply!r}", flush=True)
                self._emit("sig_status", "Speaking")
                self._emit("sig_line", reply)
                self.detector.set_speaking(True)
                try:
                    self.speaker.speak(reply)
                finally:
                    self.detector.set_speaking(False)
                time.sleep(0.8)  # echo cooldown before next listen
            # Hide later without blocking the next wake.
            threading.Timer(self.config.hud_seconds,
                            lambda: self._emit("sig_hide")).start()
        except Exception as e:
            print(f"[auratron] turn failed: {e}")
            self._emit("sig_card", "Error", str(e))
        finally:
            self.awake = False
            self._busy.release()

    def sleep(self):
        self.speaker.stop()
        self._emit("sig_hide")
        print("[auratron] sleeping (double-clap to wake)")

    # -- mic loop ------------------------------------------------------------
    def mic_loop(self):
        import numpy as np
        import sounddevice as sd

        # 2s room-tone calibration for the clap threshold.
        print("[auratron] calibrating room tone, stay quiet 2s...")
        ambient = []
        with sd.InputStream(samplerate=16000, channels=1,
                            dtype="float32") as stream:
            for _ in range(40):
                data, _ = stream.read(800)
                ambient.append(float(abs(data).max()))
        try:
            print(f"[auratron] mic: {sd.query_devices(kind='input')['name']}",
                  flush=True)
        except Exception:
            pass
        threshold = self.detector.calibrate(ambient)
        print(f"[auratron] clap threshold {threshold:.2f}. "
              "Double-clap to wake, triple-clap to sleep.")

        def callback(indata, _frames, _time, _status):
            peak = float(abs(indata).max()) if len(indata) else 0.0
            event = self.detector.feed(time.monotonic(), peak) \
                or self.detector.poll(time.monotonic())
            if event is None and self.wakeword.available:
                pcm = (indata[:, 0] * 32767).astype(np.int16)
                if self.wakeword.feed(pcm):
                    event = ClapEvent.WAKE
            if event is ClapEvent.WAKE:
                if self._approval_pending:
                    self._approval_result = True
                    self._approval_event.set()
                else:
                    threading.Thread(target=self.converse, daemon=True).start()
            elif event is ClapEvent.SLEEP:
                self.sleep()
            elif event is ClapEvent.BARGE_IN:
                self.speaker.stop()
                # Current turn holds _busy; wait for it to release, then listen.
                def _after_barge():
                    for _ in range(60):
                        if not self._busy.locked():
                            break
                        time.sleep(0.1)
                    self.converse()
                threading.Thread(target=_after_barge, daemon=True).start()

        with sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                            blocksize=800, callback=callback):
            while True:
                time.sleep(0.5)

    # -- entry ----------------------------------------------------------------
    def run(self) -> int:
        from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
        from PySide6.QtGui import QAction, QColor, QIcon, QPixmap
        from .hud import HUD

        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        self.hud = HUD()

        # Tray icon: cyan dot, menu Wake / Sleep / Quit.
        pix = QPixmap(32, 32)
        pix.fill(QColor(0, 0, 0, 0))
        from PySide6.QtGui import QPainter
        painter = QPainter(pix)
        painter.setBrush(QColor(56, 189, 248))
        painter.setPen(QColor(125, 211, 252))
        painter.drawEllipse(6, 6, 20, 20)
        painter.end()
        tray = QSystemTrayIcon(QIcon(pix), app)
        menu = QMenu()
        wake = QAction("Wake (talk)", menu)
        wake.triggered.connect(
            lambda: threading.Thread(target=self.converse, daemon=True).start())
        sleep = QAction("Sleep", menu)
        sleep.triggered.connect(self.sleep)
        quit_ = QAction("Quit", menu)
        quit_.triggered.connect(app.quit)
        menu.addActions([wake, sleep, quit_])
        tray.setContextMenu(menu)
        tray.setToolTip("Sara (Auratron) — double-clap to wake")
        tray.show()

        threading.Thread(target=self._mic_loop_safe, daemon=True).start()
        threading.Thread(target=self._reminder_loop, daemon=True).start()
        if self.hotkey is not None:
            self.hotkey.start()
        if not self.config.groq_api_key:
            self._emit("sig_show", "Setup needed")
            self._emit_card("No Groq key",
                            "Set GROQ_API_KEY (free at console.groq.com) "
                            "and restart. See README.")
        return app.exec()

    def _reminder_loop(self):
        while True:
            for r in self.reminders.due():
                self._emit("sig_show", "Reminder")
                self._emit_card("Reminder", r.text)
                self.detector.set_speaking(True)
                try:
                    self.speaker.speak(
                        f"Reminder, {self.config.owner_name}: {r.text}")
                finally:
                    self.detector.set_speaking(False)
            time.sleep(5)

    def _mic_loop_safe(self):
        while True:  # mic unplugged / device switch: keep retrying
            try:
                self.mic_loop()
            except Exception as e:
                print(f"[auratron] mic unavailable ({e}); retrying in 5s. "
                      "Check Windows Settings > Privacy > Microphone.",
                      flush=True)
                self._emit("sig_show", "Mic unavailable")
                self._emit_card("Microphone", f"{e}\nRetrying...")
                time.sleep(5)


def _pid_alive(pid: int) -> bool:
    import os, sys
    if sys.platform == "win32":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


_MUTEX_HANDLE = None
def _acquire_single_instance() -> bool:
    """One Auratron only - Windows named mutex (launcher-proof)."""
    import os, sys
    if sys.platform == "win32":
        global _MUTEX_HANDLE
        import ctypes
        _MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(
            None, False, "AuratronSaraSingleInstance")
        return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    from .config import ROOT
    lock = ROOT / ".auratron.lock"
    try:
        if lock.exists():
            pid = int(lock.read_text().strip() or 0)
            if pid and pid != os.getpid() and _pid_alive(pid):
                return False
        lock.write_text(str(os.getpid()))
        return True
    except Exception:
        return True


def main() -> int:
    import sys as _sys
    if _sys.stdout is None or "pythonw" in _sys.executable.lower():
        try:  # hidden launch: log to file so failures are visible
            from .config import ROOT
            _log = open(ROOT / "auratron.log", "a", encoding="utf-8", buffering=1)
            _sys.stdout = _log
            _sys.stderr = _log
        except Exception:
            pass
    if not _acquire_single_instance():
        print("[auratron] already running - not starting a second copy.")
        return 0
    return Jarvis(Config.load()).run()


if __name__ == "__main__":
    raise SystemExit(main())
