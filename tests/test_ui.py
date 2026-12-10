"""Tests for the terminal UI: layout, theme, pet, prompt box and slash commands."""
import io
import threading
import time

import pytest
from colorama import Fore

import ui
import teleshell as t


@pytest.fixture(autouse=True)
def fixed_width(monkeypatch):
    monkeypatch.setattr(ui, "term_width", lambda maximum=100: 80)


def box_lines(text):
    return [ui.strip_ansi(line) for line in text.splitlines()]


def assert_aligned_box(text, width=80):
    lines = box_lines(text)
    assert lines[0].startswith("╭") and lines[-1].startswith("╰")
    for line in lines:
        assert len(line) == width, repr(line)


def test_theme_is_white_and_gray_only():
    ui.apply_monochrome_theme()
    colors = {Fore.RED, Fore.YELLOW, Fore.GREEN, Fore.WHITE, Fore.CYAN, Fore.BLUE, Fore.MAGENTA}
    allowed_codes = {"\x1b[1m", "\x1b[97m", "\x1b[37m", "\x1b[90m"}
    for c in colors:
        for code in ui._ANSI_RE.findall(c):
            assert code in allowed_codes, repr(c)


def test_welcome_card_is_aligned_and_shows_info():
    out = ui.welcome({"cwd": "/home/me/project", "model": "gemini-2.5-flash", "mode": "normal",
                      "network": "online", "sentinel": "on", "memory": "JSON", "shells": "bash, sh"})
    card = out.split("\n\n")[0]
    assert_aligned_box(card)
    plain = ui.strip_ansi(out)
    for expected in ("Welcome to Tele-Shell", "/home/me/project", "gemini-2.5-flash", "Tips for getting started"):
        assert expected in plain


def test_welcome_shows_missing_key_warning():
    out = ui.strip_ansi(ui.welcome({"warning": "GEMINI_API_KEY is not set"}))
    assert "! GEMINI_API_KEY is not set" in out


def test_help_and_pet_card_are_aligned():
    assert_aligned_box(ui.help_text())
    card = ui.pet_card(3, 25, 2)
    lines = box_lines(card)
    assert len({len(line) for line in lines}) == 1
    assert "level 3" in ui.strip_ansi(card)


def test_long_lines_are_truncated_inside_box():
    out = ui.box(["x" * 500])
    assert_aligned_box(out)
    assert "…" in out


def test_permission_box_lists_actions_and_warnings():
    actions = [
        {"type": "command", "description": "Show disk usage", "details": {"shell": "powershell", "content": "Get-PSDrive C"}},
        {"type": "file", "description": "Save report", "details": {"path": "report.txt", "content": "line1\nline2"}},
    ]
    out = ui.permission_box(actions, ["! Sentinel warning (high): Elevated risk"])
    assert_aligned_box(out)
    plain = ui.strip_ansi(out)
    for expected in ("2 actions", "PowerShell(Get-PSDrive C)", "Write(report.txt)", "│ line1", "! Sentinel warning", "1. Yes", "2. No"):
        assert expected in plain


@pytest.mark.parametrize("action, expected", [
    ({"type": "command", "details": {"shell": "cmd", "content": "dir"}}, ("Cmd", "dir")),
    ({"type": "command", "details": {"shell": "bash", "content": "ls"}}, ("Bash", "ls")),
    ({"type": "edit", "details": {"path": "a.py"}}, ("Update", "a.py")),
    ({"type": "read", "details": {"path": "b.txt"}}, ("Read", "b.txt")),
    ({"type": "multi", "details": {"tasks": [{}, {}]}}, ("Batch", "2 tasks")),
])
def test_describe_action(action, expected):
    assert ui.describe_action(action) == expected


def test_tool_result_collapses_long_output(capsys):
    ui.tool_result("\n".join(f"line {i}" for i in range(12)))
    out = ui.strip_ansi(capsys.readouterr().out)
    assert "⎿  line 0" in out and "line 4" in out
    assert "line 5" not in out and "… +7 lines" in out


@pytest.mark.parametrize("answer, expected", [("1", True), ("y", True), ("YES", True), ("2", False), ("n", False), ("", False)])
def test_ask_yes_no(monkeypatch, answer, expected):
    monkeypatch.setattr("builtins.input", lambda prompt="": answer)
    assert ui.ask_yes_no() is expected


def test_pet_moods_follow_results():
    pet = ui.Pet()
    assert pet.mood == "happy"
    pet.react(success=False)
    assert pet.mood == "worried"
    for _ in range(3):
        pet.react(success=True)
    assert pet.mood == "proud"
    pet.react(risky=True)
    assert pet.mood == "alert"
    # every face fits the 5-column sprite slot
    assert {len(face) for face in ui.PET_FACES.values()} == {5}


def test_spinner_is_silent_when_not_a_terminal(capsys):
    with ui.thinking():
        pass
    assert capsys.readouterr().out == ""


def test_slash_commands_normalize():
    shell = t.TeleShell.__new__(t.TeleShell)
    assert shell._normalize_slash("/help") == "help"
    assert shell._normalize_slash("/memory show") == "memory show"
    assert shell._normalize_slash("/var/log is huge, why?") == "/var/log is huge, why?"


def test_prompt_box_renders_and_returns_input():
    pytest.importorskip("prompt_toolkit")
    pyte = pytest.importorskip("pyte")
    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.data_structures import Size
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output.vt100 import Vt100_Output

    class FakeTTY(io.StringIO):
        encoding = "utf-8"

        def isatty(self):
            return True

    stream = FakeTTY()
    output = Vt100_Output(stream, lambda: Size(rows=12, columns=80), term="xterm")
    snapshot = []
    with create_pipe_input() as inp, create_app_session(input=inp, output=output):
        box = ui.PromptBox(force_interactive=True)
        box.app_input, box.app_output = inp, output

        def drive():
            time.sleep(0.3)
            inp.send_text("\x1b[1;1R")          # answer the cursor-position query like a real terminal
            inp.send_text("why is my disk full?")
            time.sleep(0.6)
            snapshot.append(stream.getvalue())
            inp.send_text("\r")

        threading.Thread(target=drive, daemon=True).start()
        result = box.ask(status="normal · sentinel on")

    assert result == "why is my disk full?"
    screen = pyte.Screen(80, 12)
    pyte.Stream(screen).feed(snapshot[0])
    rows = [line.rstrip() for line in screen.display if line.strip()]
    assert rows[0].startswith("╭") and rows[0].endswith("╮")
    assert rows[1].startswith("│ > why is my disk full?") and rows[1].endswith("│")
    assert rows[2].startswith("╰") and rows[2].endswith("╯")
    assert "normal · sentinel on" in rows[3]
