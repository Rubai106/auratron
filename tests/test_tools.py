"""Tool allowlist + approval gate tests (dry-run, nothing executes)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from auratron.tools import PCTools


def make(approve=False):
    return PCTools(approve=lambda _d: approve, dry_run=True)


def test_allowlisted_command_ok():
    assert make().call("run_command", {"name": "whoami"}).ok


def test_non_allowlisted_command_refused():
    for bad in ["format_c", "rm_rf", "powershell", "del", ""]:
        result = make().call("run_command", {"name": bad})
        assert not result.ok, bad


def test_unknown_tool_refused():
    assert not make().call("launch_missiles", {}).ok


def test_known_app_ok_unknown_app_refused():
    assert make().call("open_app", {"name": "notepad"}).ok
    assert not make().call("open_app", {"name": "definitely-not-an-app"}).ok
    assert not make().call("open_app", {"name": "C:/evil/malware.exe"}).ok


def test_url_scheme_gate():
    assert make().call("open_url", {"url": "https://github.com"}).ok
    for bad in ["file:///C:/Windows", "javascript:alert(1)", "not a url"]:
        assert not make().call("open_url", {"url": bad}).ok, bad


def test_destructive_needs_approval(tmp_path=None):
    import tempfile, os
    fd, path = tempfile.mkstemp()
    os.close(fd)
    try:
        denied = make(approve=False).call("delete_file", {"path": path})
        assert not denied.ok and os.path.exists(path)
        allowed = make(approve=True).call("delete_file", {"path": path})
        assert allowed.ok  # dry_run: reports ok, file untouched
        assert os.path.exists(path)
    finally:
        os.unlink(path)


def test_shutdown_needs_approval():
    assert not make(approve=False).call("shutdown", {}).ok
    assert make(approve=True).call("shutdown", {}).ok


def test_kill_process_name_validation():
    tools = make(approve=True)
    assert tools.call("kill_process", {"image_name": "notepad.exe"}).ok
    assert not tools.call("kill_process", {"image_name": "../evil.exe"}).ok
    assert not tools.call("kill_process", {"image_name": "notepad"}).ok


def test_media_action_validation():
    assert make().call("media", {"action": "play_pause"}).ok
    assert not make().call("media", {"action": "explode"}).ok


def test_search_files(tmp_path=None):
    import tempfile, os
    with tempfile.TemporaryDirectory() as root:
        Path(root, "duemate-notes.txt").write_text("x")
        Path(root, "other.txt").write_text("x")
        tools = PCTools(dry_run=True, search_roots=[root])
        result = tools.call("search_files", {"query": "duemate"})
        assert result.ok and "duemate-notes.txt" in result.message
        assert not tools.call("search_files", {"query": "zzz-nothing"}).ok


def test_handoff_to_muse():
    result = make().call("handoff_to_muse",
                         {"instruction": "Check DueMate CI"})
    assert result.ok and "Check DueMate CI" in result.message
