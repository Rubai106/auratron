# Auratron

Double-clap, and she wakes: holographic arc-reactor HUD over whatever you're
doing, voice in, voice out, hands on your PC. Triple-clap puts her to sleep.
Clap while she's talking and she stops and listens (barge-in).

## The honest brain note (read this)

**Muse — your personal agent with your memory, GitHub, calendar — has no
public API.** No Jarvis shell, this one included, can use Muse as its brain.
So this shell's brain is **Groq's free tier** (OpenAI-compatible), which is
plenty for local PC commands: open apps, search files, screenshots, media,
web search. For anything that needs Muse — memory, GitHub work, deadlines,
long multi-step tasks — the shell does a **handoff**: it copies the
instruction to your clipboard and opens Muse; you paste (or just say it on a
Muse voice call). That one paste is the current limit of the bridge. If Meta
ever ships a Muse API, the brain module swaps in one file (`brain.py`).

## What works in v1

- **Double-clap wake / triple-clap sleep / clap barge-in** — 100% local
  detection, room-tone calibration at startup, timing + spike logic so
  single claps, echoes and slow claps don't trigger her.
- **HUD overlay** — transparent, frameless, always-on-top, never steals
  focus. Rotating cyan rings, breathing glowing core, voice waveform,
  status + spoken line + result cards. Bottom-right of your screen.
- **Voice in** — records after wake until you stop talking, transcribes
  with Groq Whisper (free tier; Bangla works).
- **Voice out** — edge-tts (natural voice, online) with pyttsx3/SAPI
  offline fallback.
- **PC tools** — open known apps/folders/URLs, Google search, screenshot
  to Pictures, media + volume keys, file search under your home folder,
  allowlisted diagnostic commands (`whoami`, `ipconfig`, `tasklist`, …).
- **Approval gate** — delete file, kill process, shutdown/restart ask
  first (spoken + HUD card; double-clap approves, 10s silence refuses).
  No arbitrary shell commands, ever; no `shell=True` anywhere.
- **Push-to-talk hotkey** — Ctrl+Alt+Space (config: `hotkey`,
  `hotkey_enabled`) for noisy rooms; degrades gracefully if unavailable.
- **Reminders/timers** — "remind me in 20 minutes to call Simanta";
  spoken + HUD card when due, persisted in `reminders.json` across
  restarts. List/cancel by voice too.
- **Clipboard tools** — "what's on my clipboard?" / "copy that";
  also powers the Muse handoff.
- **System card** — "how's my PC?" for CPU/RAM/disk/battery (psutil).
- **Conversation memory** — last 20 exchanges in local `memory.json`
  (gitignored), loaded on start; say "forget that" to clear.
- **Bangla** — Whisper auto-detects language (`whisper_language` can
  force `"bn"`); she replies in your language. Bangla TTS voice option:
  set `tts_voice` to `bn-BD-NabanitaNeural`.
- **Tray icon** — Wake / Sleep / Quit, for when clapping is awkward.
- **Optional wake word** — openWakeWord module included but off by
  default; see `requirements-optional.txt`.

## Privacy

The mic is always *listened to locally* for claps (that's how wake works),
but **no audio leaves your PC until you give a command** — then only that
command clip goes to Groq for transcription, and the text to Groq for the
reply. edge-tts sends the reply text to Microsoft's speech service; switch
`tts_engine` to `pyttsx3` in `config.json` for fully offline voice.
Your Groq key lives only in the `GROQ_API_KEY` environment variable —
never in this repo or `config.json`.

## Setup (Windows, ~5 minutes, all free, no card)

1. Install **Python 3.11+** from python.org (tick "Add to PATH").
2. Get a free Groq key at **console.groq.com** (you already have one).
3. In this folder, double-click **`install.bat`** (creates `.venv`,
   installs dependencies, creates `config.json`, and puts an
   **Auratron icon on your Desktop** + Start Menu).
4. Set your key once, then **close that terminal completely** (`setx`
   only applies to terminals opened after it):
   ```
   setx GROQ_API_KEY "your-key-here"
   ```
5. Allow mic access: Windows Settings → Privacy → Microphone → on.
6. Double-click the **Auratron icon on your Desktop**. Stay quiet 2s
   for calibration, then **double-clap** and say e.g. *"open VS Code"*,
   *"search my files for duemate"*, *"take a screenshot"*, *"pause the
   music"*, or *"ask Muse to check DueMate CI"* (handoff).

## Use it like software

After the one-time setup above, Auratron is just an app — **no VS Code,
no terminal, ever**:

- **Start her:** double-click the **Auratron** icon on your Desktop (or
  Start Menu). No black console window — she lives in the system tray,
  HUD appears when you double-clap. Triple-clap puts her to sleep;
  tray icon → Quit closes her fully.
- **Wake with your PC:** double-click **`enable_startup.bat`** once and
  she starts automatically every time Windows boots. Undo anytime with
  **`disable_startup.bat`**.
- **Forgot the shortcut?** Double-click **`Auratron.bat`** in this
  folder, or re-run `create_shortcut.ps1`.
- **Something wrong?** If she's not installed or the Groq key is
  missing, you get a friendly popup saying exactly what to do — not a
  silent failure.
- **Update:** `git pull` in this folder, then double-click the icon.
- **Uninstall:** delete this folder, the Desktop/Start Menu shortcuts,
  and run `disable_startup.bat` first if you enabled startup. Nothing
  else is left behind.
- **Want a single .exe?** Optional: double-click **`build_exe.bat`**
  (PyInstaller, `auratron.spec`). First build takes minutes and
  `dist\Auratron.exe` is large (~100–200 MB). You don't need it — the
  shortcut already behaves like software.

Default brain model is `openai/gpt-oss-120b` (the old
`llama-3.3-70b-versatile` left Groq's free tier in Aug 2026); ears are
`whisper-large-v3-turbo`.

Tuning: if claps don't register, lower `clap_threshold` in `config.json`
(try 0.25); if she wakes on door slams, raise it (try 0.45). Groq model
ids change occasionally — if replies error with 404, check
console.groq.com for current ids and update `groq_model`/`whisper_model`.

## Honest limits

- Turn-by-turn voice, not realtime duplex. Wake-to-listening is instant;
  answers take ~2–5s (transcribe + model + speech).
- She opens/arranges apps but doesn't click inside them (Figma canvas,
  game menus) — fine clicking stays yours.
- Only works while the PC is on and the shell is running. Phone version
  is a later, push-to-talk build (Android kills always-listening apps).
- Groq free tier has daily limits; heavy use can hit 429s — she'll say so.
- Muse handoff needs your paste. No way around that today.

## Tests

```
python tests/run_tests.py
```
36 tests: synthetic clap sequences, tool safety (allowlist, URL scheme
gate, approval gate), mocked-Groq brain/config, and a full end-to-end
simulation (clap -> fake audio -> mocked Whisper -> brain tool calls ->
tools -> captured speech; triple-clap sleep, barge-in, destructive
approve/refuse, reminders, clipboard, memory, hotkey fallback).
GUI/mic/live-Groq paths need your PC to verify.

## Layout

```
auratron/
  clap.py      local clap detection (pure logic, tested)
  wakeword.py  optional openWakeWord module (off by default)
  speech.py    record + Groq Whisper STT, edge-tts/pyttsx3 TTS
  brain.py     Groq chat + tool-calling, Muse handoff honesty note
  tools.py     PC tools, allowlist, approval gate (tested)
  hud.py       PySide6 holographic overlay
  app.py       orchestration + tray icon
  config.py    config.json + GROQ_API_KEY from env
  reminders.py persisted reminders/timers
  memory.py    persisted conversation memory
  hotkey.py    push-to-talk global hotkey
tests/         clap + tools + brain/config + end-to-end suites
```
