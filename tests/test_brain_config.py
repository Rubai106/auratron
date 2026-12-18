"""Brain tool-calling with mocked Groq + config robustness."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["GROQ_API_KEY"] = "test-key-not-real"

from auratron.brain import Brain
from auratron.config import Config
from auratron.tools import PCTools


class FakeResp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


def test_tool_call_round_trip():
    replies = [
        FakeResp(200, {"choices": [{"message": {
            "role": "assistant", "content": None,
            "tool_calls": [{"id": "c1", "function": {
                "name": "open_app", "arguments": '{"name": "notepad"}'}}]}}]}),
        FakeResp(200, {"choices": [{"message": {
            "role": "assistant", "content": "Opened Notepad."}}]}),
    ]
    brain = Brain(Config(), PCTools(dry_run=True),
                  poster=lambda *a, **k: replies.pop(0))
    assert brain.ask("open notepad") == "Opened Notepad."
    assert brain.history[-2]["role"] == "tool"


def test_groq_errors_are_spoken_not_raised():
    brain = Brain(Config(), PCTools(dry_run=True),
                  poster=lambda *a, **k: FakeResp(429, {}))
    assert "limit" in brain.ask("hi")
    brain = Brain(Config(), PCTools(dry_run=True),
                  poster=lambda *a, **k: FakeResp(404, {}))
    assert "404" in brain.ask("hi")

    def boom(*a, **k):
        raise ConnectionError("down")
    brain = Brain(Config(), PCTools(dry_run=True), poster=boom)
    assert "couldn't reach Groq" in brain.ask("hi")


def test_bad_tool_arguments_do_not_crash():
    replies = [
        FakeResp(200, {"choices": [{"message": {
            "role": "assistant", "content": None,
            "tool_calls": [{"id": "c1", "function": {
                "name": "open_app", "arguments": "not json"}}]}}]}),
        FakeResp(200, {"choices": [{"message": {
            "role": "assistant", "content": "Sorry."}}]}),
    ]
    brain = Brain(Config(), PCTools(dry_run=True),
                  poster=lambda *a, **k: replies.pop(0))
    assert brain.ask("open something") == "Sorry."


def test_config_bad_json_and_types():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d, "config.json")
        p.write_text("{not json")
        assert Config.load(p).owner_name == "Rubai"
        p.write_text(json.dumps({"clap_threshold": "loud",
                                 "owner_name": 42,
                                 "search_roots": "C:/",
                                 "tts_engine": "bogus",
                                 "hud_seconds": 9999}))
        cfg = Config.load(p)
        assert cfg.clap_threshold == 0.35
        assert cfg.owner_name == "Rubai"
        assert isinstance(cfg.search_roots, list)
        assert cfg.tts_engine == "edge"
        assert cfg.hud_seconds == 120.0


def test_default_model_is_free_tier_current():
    assert Config().groq_model == "openai/gpt-oss-120b"
    assert Config().whisper_model == "whisper-large-v3-turbo"
