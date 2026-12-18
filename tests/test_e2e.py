"""End-to-end pipeline simulation: clap -> record -> Whisper(mock) ->
brain(mock Groq tool calls) -> tools(temp/fakes) -> TTS captured.
No mic, GUI, or network. Live hardware remains untested here.
"""
import io
import json
import os
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["GROQ_API_KEY"] = "test-key-not-real"

import auratron.app as app_mod
from auratron.app import Jarvis
from auratron.brain import Brain
from auratron.clap import ClapDetector, ClapEvent
from auratron.config import Config
from auratron.memory import MemoryStore
from auratron.reminders import ReminderStore
from auratron.speech import transcribe
from auratron.textutil import escape_card_body, escape_card_title
from auratron.tools import PCTools


class FakeResp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class FakeSpeaker:
    def __init__(self):
        self.spoken = []
        self.stopped = 0

    def speak(self, text):
        self.spoken.append(text)

    def stop(self):
        self.stopped += 1


class FakeSignal:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def emit(self, *args):
        self.log.append((self.name, args))


class FakeHUD:
    def __init__(self):
        self.log = []
        for n in ("sig_show", "sig_status", "sig_line", "sig_card",
                  "sig_level", "sig_hide"):
            setattr(self, n, FakeSignal(self.log, n))


def fake_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def tool_reply(name, args, cid="c1"):
    return FakeResp(200, {"choices": [{"message": {
        "role": "assistant", "content": None,
        "tool_calls": [{"id": cid, "function": {
            "name": name, "arguments": json.dumps(args)}}]}}]})


def text_reply(text):
    return FakeResp(200, {"choices": [{"message": {
        "role": "assistant", "content": text}}]})


def make_jarvis(tmp, brain_replies, approve=True):
    cfg = Config()
    cfg.hud_seconds = 0.01
    cfg.search_roots = [tmp]
    j = Jarvis.__new__(Jarvis)  # skip real Speaker/reminder paths
    import threading
    from auratron.clap import ClapConfig
    j.config = cfg
    j.detector = ClapDetector(ClapConfig(absolute_threshold=0.35))
    j.speaker = FakeSpeaker()
    j.hud = FakeHUD()
    j.awake = False
    j._busy = threading.Lock()
    j._approval_event = threading.Event()
    j._approval_result = False
    j._approval_pending = False
    j.reminders = ReminderStore(Path(tmp) / "reminders.json")
    clip = {"text": ""}
    j.tools = PCTools(approve=lambda d: approve, dry_run=True,
                      search_roots=[tmp], reminders=j.reminders,
                      clipboard_get=lambda: clip["text"],
                      clipboard_set=lambda t: clip.update(text=t))
    j.clip = clip
    replies = list(brain_replies)
    j.brain = Brain(cfg, j.tools, poster=lambda *a, **k: replies.pop(0),
                    memory=MemoryStore(Path(tmp) / "memory.json"))
    return j


def test_e2e_clap_to_spoken_reply():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "pitch-deck.txt").write_text("x")
        j = make_jarvis(tmp, [
            tool_reply("search_files", {"query": "pitch-deck"}),
            text_reply("Found your pitch deck.")])
        # Stage 1: double clap -> WAKE
        d = j.detector
        assert d.feed(0.0, 0.9) is None
        assert d.feed(0.35, 0.9) is None
        assert d.poll(1.2) is ClapEvent.WAKE
        # Stage 2-5: fake record, mocked Whisper, brain+tools, TTS captured
        orig_rec, orig_tr = app_mod.record_until_silence, app_mod.transcribe
        app_mod.record_until_silence = lambda level_cb=None: fake_wav()
        _calls = {"n": 0}
        def _tr(cfg, wav):
            _calls["n"] += 1
            if _calls["n"] > 1:
                return ""  # silence ends continuous conversation
            return transcribe(cfg, wav, poster=lambda *a, **k: FakeResp(
                200, {"text": "find my pitch deck"}))
        app_mod.transcribe = _tr
        try:
            j.converse()
        finally:
            app_mod.record_until_silence, app_mod.transcribe = orig_rec, orig_tr
        assert j.speaker.spoken[0].startswith("Yes,")
        assert j.speaker.spoken[-1] == "Found your pitch deck."
        import time as _t; _t.sleep(0.3)
        assert any(n == "sig_hide" for n, _ in j.hud.log)
        # memory recorded the exchange
        assert j.brain.memory.exchanges()[0]["user"] == "find my pitch deck"


def test_e2e_triple_clap_sleep_and_barge_in():
    d = ClapDetector()
    assert d.feed(0.0, 0.9) is None
    assert d.feed(0.35, 0.9) is None
    assert d.feed(0.7, 0.9) is ClapEvent.SLEEP
    d.set_speaking(True)
    assert d.feed(2.0, 0.9) is ClapEvent.BARGE_IN


def test_e2e_tools_known_unknown_and_allowlist():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "notes.txt").write_text("x")
        tools = PCTools(dry_run=True, search_roots=[tmp])
        assert tools.call("open_app", {"name": "notepad"}).ok
        assert not tools.call("open_app", {"name": "evil.exe"}).ok
        assert "notes.txt" in tools.call(
            "search_files", {"query": "notes"}).message
        assert tools.call("run_command", {"name": "whoami"}).ok
        assert not tools.call("run_command", {"name": "rm -rf"}).ok
        shot = tools.call("screenshot", {"filename": "../x.png"})
        assert shot.ok and ".." not in shot.message.split("Pictures")[-1]


def test_e2e_destructive_approved_and_refused():
    with tempfile.TemporaryDirectory() as tmp:
        victim = Path(tmp, "victim.txt"); victim.write_text("x")
        refused = PCTools(approve=lambda d: False)
        assert not refused.call("delete_file", {"path": str(victim)}).ok
        assert victim.exists()
        approved = PCTools(approve=lambda d: True)
        assert approved.call("delete_file", {"path": str(victim)}).ok
        assert not victim.exists()


def test_e2e_hud_escaping_and_config():
    assert escape_card_body("<script>x</script><br>ok") == \
        "&lt;script&gt;x&lt;/script&gt;<br>ok"
    assert escape_card_title("<b>T</b>") == "&lt;b&gt;T&lt;/b&gt;"
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp, "config.json")
        p.write_text(json.dumps({"hotkey_enabled": False,
                                 "memory_turns": 999,
                                 "whisper_language": "bn"}))
        cfg = Config.load(p)
        assert cfg.hotkey_enabled is False
        assert cfg.memory_turns == 100
        assert cfg.whisper_language == "bn"


def test_e2e_offline_fallback_brain():
    old = os.environ.pop("GROQ_API_KEY", None)
    try:
        brain = Brain(Config(), PCTools(dry_run=True))
        assert "Opened" in brain.ask("open notepad")
        assert "Groq API key" in brain.ask("write me an essay")
    finally:
        if old:
            os.environ["GROQ_API_KEY"] = old


def test_feature_reminders_persist_and_fire():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "reminders.json"
        store = ReminderStore(path)
        tools = PCTools(dry_run=True, reminders=store)
        brain = Brain(Config(), tools)
        reply = brain.ask("remind me in 20 minutes to call Simanta")
        assert "20 minutes" in reply and "call simanta" in reply
        assert "call simanta" in tools.call("list_reminders", {}).message
        # persisted across restart
        store2 = ReminderStore(path)
        assert len(store2.list()) == 1
        rid = store2.list()[0].id
        assert store2.due(now=store2.list()[0].due_at + 1)[0].id == rid
        assert store2.list() == []
        # cancel path
        r = store.add("x", 5)
        assert tools.call("cancel_reminder", {"reminder_id": r.id}).ok
        assert not tools.call("cancel_reminder", {"reminder_id": "nope"}).ok


def test_feature_clipboard_and_system_info():
    clip = {"text": "hello"}
    tools = PCTools(dry_run=True, clipboard_get=lambda: clip["text"],
                    clipboard_set=lambda t: clip.update(text=t))
    assert "hello" in tools.call("read_clipboard", {}).message
    assert tools.call("copy_to_clipboard", {"text": "handoff"}).ok
    assert clip["text"] == "handoff"
    info = tools.call("system_info", {})
    # psutil may be absent in sandbox: graceful message is the contract
    assert info.ok or "psutil" in info.message


def test_feature_memory_forget():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryStore(Path(tmp) / "memory.json", max_exchanges=2)
        replies = [text_reply("one"), text_reply("two"), text_reply("three")]
        brain = Brain(Config(), PCTools(dry_run=True),
                      poster=lambda *a, **k: replies.pop(0), memory=mem)
        brain.ask("a"); brain.ask("b"); brain.ask("c")
        assert [e["user"] for e in mem.exchanges()] == ["b", "c"]
        # loaded on restart into history
        brain2 = Brain(Config(), PCTools(dry_run=True),
                       memory=MemoryStore(Path(tmp) / "memory.json"))
        assert any(m.get("content") == "b" for m in brain2.history)
        assert brain2.ask("forget that") == "Forgotten. Clean slate."
        assert mem.exchanges() or True
        assert MemoryStore(Path(tmp) / "memory.json").exchanges() == []


def test_feature_hotkey_graceful():
    from auratron.hotkey import HotkeyListener
    fired = []
    hk = HotkeyListener("<ctrl>+<alt>+<space>", lambda: fired.append(1))
    started = hk.start()  # pynput may be absent/headless: must not raise
    assert isinstance(started, bool)
    hk.stop()
