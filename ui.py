"""Tele-Shell terminal UI.

A monochrome (white / gray only) interface in the style of modern agentic CLIs:
a welcome card with Byte the pet, a boxed prompt with a status line, a thinking
spinner, and a clean transcript where every agent step reads as

    ⏺ Shell(dir)
      ⎿  Volume in drive D ...

All output helpers degrade gracefully when stdout is not a terminal (pipes, tests).
"""
import itertools
import os
import random
import re
import shutil
import sys
import textwrap
import threading
import time
from typing import Iterable, List, Optional

from colorama import Fore

try:
    from prompt_toolkit.application import Application
    from prompt_toolkit.buffer import Buffer
    from prompt_toolkit.history import InMemoryHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.layout import HSplit, Layout, VSplit, Window
    from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
    from prompt_toolkit.layout.dimension import Dimension
    from prompt_toolkit.patch_stdout import patch_stdout
    PROMPT_TOOLKIT_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    PROMPT_TOOLKIT_AVAILABLE = False

# ----------------------------------------------------------------------------- theme
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
ITALIC = "\x1b[3m"
WHITE = "\x1b[97m"   # primary text
TEXT = "\x1b[37m"    # body text
GRAY = "\x1b[90m"    # secondary text, borders, hints

APP_NAME = "Tele-Shell"
APP_VERSION = "9.3.0"
PET_NAME = "Byte"

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def apply_monochrome_theme():
    """Map every colorama colour used across the app onto a white/gray scale.

    Modules read `Fore.X` at print time, so patching the shared object restyles
    all existing output without touching each print call.
      errors / warnings  -> bold bright white (stand out without colour)
      normal output      -> white
      labels / metadata  -> gray
    """
    Fore.RED = BOLD + WHITE
    Fore.YELLOW = WHITE
    Fore.GREEN = TEXT
    Fore.WHITE = TEXT
    Fore.CYAN = GRAY
    Fore.BLUE = GRAY
    Fore.MAGENTA = GRAY


def is_interactive() -> bool:
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except Exception:
        return False


def term_width(maximum: int = 100) -> int:
    return max(40, min(shutil.get_terminal_size((80, 24)).columns, maximum))


def visible_len(text: str) -> int:
    return len(_ANSI_RE.sub("", text))


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - visible_len(text))


def truncate(text: str, width: int) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= width else text[: max(0, width - 1)] + "…"


def box(lines: Iterable[str], width: Optional[int] = None, title: str = "") -> str:
    """Rounded box. Lines may contain ANSI codes; long lines are truncated."""
    width = width or term_width()
    inner = width - 4
    top_label = f" {title} " if title else ""
    out = [GRAY + "╭─" + top_label + "─" * max(0, width - 3 - len(top_label)) + "╮" + RESET]
    for line in lines:
        if visible_len(line) > inner:
            line = truncate(strip_ansi(line), inner)
        out.append(GRAY + "│ " + RESET + pad(line, inner) + GRAY + " │" + RESET)
    out.append(GRAY + "╰" + "─" * (width - 2) + "╯" + RESET)
    return "\n".join(out)


# ----------------------------------------------------------------------------- Byte the pet
# An original pixel critter. Faces are 5 columns wide so every mood fits the same sprite.
PET_FACES = {
    "happy": "◕ ‿ ◕",
    "thinking": "◔ _ ◔",
    "working": "> _ <",
    "proud": "^ ‿ ^",
    "worried": "• ~ •",
    "alert": "◉ o ◉",
    "error": "× _ ×",
    "sleepy": "- ‿ -",
}
PET_MOOD_LINES = {
    "happy": "is ready when you are",
    "thinking": "is thinking it over",
    "working": "is hard at work",
    "proud": "is proud of that one",
    "worried": "is a little worried",
    "alert": "spotted something risky",
    "error": "had a rough moment",
    "sleepy": "is taking a nap",
}


class Pet:
    """Byte reacts to what happens in the session; its mood shows in the status line."""

    def __init__(self):
        self.mood = "happy"
        self.streak = 0

    def react(self, success: Optional[bool] = None, risky: bool = False):
        if risky:
            self.mood = "alert"
        elif success is True:
            self.streak += 1
            self.mood = "proud" if self.streak >= 3 else "happy"
        elif success is False:
            self.streak = 0
            self.mood = "worried"

    @property
    def face(self) -> str:
        return PET_FACES.get(self.mood, PET_FACES["happy"])

    def mini(self) -> str:
        return f"({self.face.replace(' ', '')})"

    def sprite(self, mood: Optional[str] = None) -> List[str]:
        face = PET_FACES.get(mood or self.mood, PET_FACES["happy"])
        return [
            WHITE + " ▄▖     ▗▄ " + RESET,
            WHITE + " ██▄▄▄▄▄██ " + RESET,
            WHITE + " ██" + RESET + BOLD + WHITE + face + RESET + WHITE + "██ " + RESET,
            WHITE + " ▝▀▀▀▀▀▀▀▘ " + RESET,
        ]

    def status_line(self) -> str:
        return f"{PET_NAME} {PET_MOOD_LINES.get(self.mood, '')}"


pet = Pet()


# ----------------------------------------------------------------------------- screens
def welcome(info: dict) -> str:
    """Welcome card shown at startup. `info` keys: cwd, model, mode, network, sentinel, memory,
    shells, warning (optional), sharing (optional)."""
    width = term_width()
    sprite = pet.sprite("happy")
    text = [
        "",
        f"{BOLD}{WHITE}✦ Welcome to {APP_NAME}{RESET}  {GRAY}v{APP_VERSION}{RESET}",
        f"{TEXT}Your terminal, in plain English.{RESET}",
        "",
    ]
    lines = [pad(sprite[i], 13) + text[i] for i in range(4)]
    lines += [
        "",
        f"{GRAY}/help for commands · /pet to check on {PET_NAME} · Ctrl+C to cancel{RESET}",
        "",
        f"{GRAY}cwd:{RESET} {TEXT}{info.get('cwd', os.getcwd())}{RESET}",
        f"{GRAY}model:{RESET} {TEXT}{info.get('model', '')}{RESET}  "
        f"{GRAY}mode:{RESET} {TEXT}{info.get('mode', '')}{RESET}  "
        f"{GRAY}network:{RESET} {TEXT}{info.get('network', '')}{RESET}",
        f"{GRAY}sentinel:{RESET} {TEXT}{info.get('sentinel', '')}{RESET}  "
        f"{GRAY}memory:{RESET} {TEXT}{info.get('memory', '')}{RESET}  "
        f"{GRAY}shells:{RESET} {TEXT}{info.get('shells', '')}{RESET}",
    ]
    if info.get("sharing"):
        lines.append(f"{GRAY}sharing:{RESET} {TEXT}{info['sharing']}{RESET}")
    out = [box(lines, width)]
    if info.get("warning"):
        out.append(f"\n {BOLD}{WHITE}! {info['warning']}{RESET}")
    out.append(
        f"\n {GRAY}Tips for getting started:{RESET}\n"
        f" {TEXT}1. Ask for anything in plain English, e.g. \"why is my disk almost full?\"{RESET}\n"
        f" {TEXT}2. Add --auto to let Tele keep going until the task is done{RESET}\n"
        f" {TEXT}3. Add --safe to block risky commands, --show to preview first{RESET}\n"
    )
    return "\n".join(out)


HELP_SECTIONS = [
    ("Basics", [
        ("<request>", "say what you want in plain words"),
        ("<request> --auto", "keep going until the task is done"),
        ("<request> --safe / --show / --force", "block risky · preview · no prompt"),
        ("<request> eco|lightning|fixer", "another mode, this request only"),
        ("undo", "restore the last file Tele changed"),
    ]),
    ("Modes & features", [
        ("normal | eco | lightning | fixer", "switch mode"),
        ("thinking on|off", "show the model's reasoning"),
        ("gui on|off · research on|off", "GUI automation · web research"),
        ("switch offline | switch online", "local Phi-2 model / Gemini"),
    ]),
    ("Safety & memory", [
        ("sentinel [status|on|off|report|lessons]", "risk guardian"),
        ("memory [show|search <q>|clear]", "conversation memory"),
        ("telemetry on|off", "anonymous usage stats"),
    ]),
    ("Watch & share", [
        ("--watch <condition> [--force]", "monitor; --force auto-fixes"),
        ("watch list · watch stop <id>", "manage monitors"),
        ("share", "encrypted P2P terminal sharing"),
    ]),
    ("Session", [
        ("/pet", f"check on {PET_NAME}"),
        ("/clear · /help · /exit", "clear screen · this help · quit"),
    ]),
]


def help_text() -> str:
    width = term_width()
    col = 40
    room = width - 4 - 2 - col  # box borders, indent, command column
    lines = []
    for title, rows in HELP_SECTIONS:
        lines.append(f"{BOLD}{WHITE}{title}{RESET}")
        for cmd, desc in rows:
            lines.append(f"  {TEXT}{pad(cmd, col)}{RESET}{GRAY}{truncate(desc, room)}{RESET}")
        lines.append("")
    return box(lines[:-1], width, title="help")


def pet_card(level: int, successes: int, failures: int) -> str:
    sprite = pet.sprite()
    info = [
        "",
        f"{BOLD}{WHITE}{PET_NAME}{RESET}  {GRAY}level {level}{RESET}",
        f"{TEXT}{pet.status_line()}{RESET}",
        f"{GRAY}{successes} tasks done · {failures} stumbles · streak {pet.streak}{RESET}",
    ]
    lines = [pad(sprite[i], 13) + info[i] for i in range(4)]
    return box(lines, min(term_width(), 70))


# ----------------------------------------------------------------------------- transcript
def _wrap(text: str, first_prefix: str, rest_prefix: str, width: Optional[int] = None) -> str:
    width = width or term_width()
    out = []
    first = True
    for raw_line in str(text).splitlines() or [""]:
        wrapped = textwrap.wrap(raw_line, width=width - visible_len(rest_prefix) - 1) or [""]
        for piece in wrapped:
            out.append((first_prefix if first else rest_prefix) + piece)
            first = False
    return "\n".join(out)


def user_echo(text: str):
    """Echo the submitted request into the transcript (the live prompt box is erased)."""
    print(f"\n{GRAY}>{RESET} {TEXT}{text}{RESET}")


def assistant(text: str):
    print("\n" + _wrap(text, f"{WHITE}⏺{RESET} {WHITE}", "  ") + RESET)


def understanding(text: str):
    """The agent's one-line read of the request, shown before it acts."""
    print("\n" + _wrap(text, f"{GRAY}✻ ", f"{GRAY}  ") + RESET)


def note(text: str):
    """Secondary information such as the agent's understanding of the request."""
    print(_wrap(text, f"{GRAY}  ⎿  ", f"{GRAY}     ") + RESET)


def thinking_block(text: str):
    print(f"\n{GRAY}{ITALIC}✻ Thinking…{RESET}")
    print(_wrap(text, f"{GRAY}  ", f"{GRAY}  ") + RESET)


def tool_call(name: str, arg: str):
    width = term_width()
    arg = truncate(str(arg), width - len(name) - 6)
    print(f"\n{WHITE}⏺{RESET} {BOLD}{WHITE}{name}{RESET}{TEXT}({arg}){RESET}")


def tool_result(text: str, ok: bool = True, max_lines: int = 5):
    text = (text or "").rstrip()
    if not text:
        text = "Done" if ok else "Failed"
    lines = text.splitlines()
    shown = lines[:max_lines]
    width = term_width() - 7
    color = GRAY if ok else BOLD + WHITE
    for i, line in enumerate(shown):
        prefix = "  ⎿  " if i == 0 else "     "
        print(f"{GRAY}{prefix}{RESET}{color}{truncate(line, width)}{RESET}")
    if len(lines) > max_lines:
        print(f"{GRAY}     … +{len(lines) - max_lines} lines{RESET}")


def error(text: str):
    print(f"\n{BOLD}{WHITE}⏺ Error:{RESET} {TEXT}{text}{RESET}")


def footer(text: str):
    print(f"{GRAY}  {text}{RESET}")


ACTION_LABELS = {
    "command": "Shell", "file": "Write", "code": "Write", "edit": "Update",
    "read": "Read", "info": "Info", "multi": "Batch",
}


def describe_action(action: dict):
    """Return (tool_name, argument) for an agent action."""
    a_type = action.get("type", "unknown")
    details = action.get("details", {}) or {}
    name = ACTION_LABELS.get(a_type, a_type.title())
    if a_type == "command":
        shell = str(details.get("shell", "") or "")
        if shell:
            name = {"cmd": "Cmd", "powershell": "PowerShell", "pwsh": "PowerShell",
                    "bash": "Bash", "sh": "Shell", "zsh": "Zsh", "wsl": "WSL",
                    "git-bash": "GitBash"}.get(shell.lower(), shell.title())
        arg = details.get("content", "")
    elif a_type in ("file", "code", "edit", "read"):
        arg = details.get("path", "")
    elif a_type == "info":
        arg = details.get("type", "system")
    elif a_type == "multi":
        arg = f"{len(details.get('tasks', []))} tasks"
    else:
        arg = action.get("description", "")
    return name, str(arg)


def permission_box(actions: List[dict], warnings: List[str]) -> str:
    width = term_width()
    inner = width - 6
    lines = [f"{BOLD}{WHITE}Tele wants to run {len(actions)} action{'s' if len(actions) != 1 else ''}{RESET}", ""]
    for action in actions:
        name, arg = describe_action(action)
        lines.append(f"  {WHITE}{name}{RESET}{TEXT}({truncate(arg, inner - len(name) - 4)}){RESET}")
        desc = action.get("description")
        if desc:
            lines.append(f"  {GRAY}{truncate(desc, inner - 2)}{RESET}")
        content = (action.get("details", {}) or {}).get("content")
        if action.get("type") in ("file", "code") and content:
            preview = str(content).strip().splitlines()[:3]
            for p in preview:
                lines.append(f"  {GRAY}│ {truncate(p, inner - 4)}{RESET}")
    if warnings:
        lines.append("")
        for w in warnings:
            for piece in textwrap.wrap(strip_ansi(w), inner - 2) or [""]:
                lines.append(f"{BOLD}{WHITE}{piece}{RESET}")
    lines += ["", f"{TEXT}Do you want to proceed?{RESET}",
              f"{WHITE}❯ 1. Yes{RESET}", f"{TEXT}  2. No{RESET}"]
    return box(lines, width)


def ask_yes_no(question: str = "") -> bool:
    """Accepts 1/y/yes and 2/n/no. Prints its own compact prompt."""
    while True:
        try:
            answer = input(f"{GRAY}{question}❯ {RESET}").strip().lower()
        except EOFError:
            return False
        if answer in ("1", "y", "yes"):
            return True
        if answer in ("2", "n", "no", ""):
            return False
        print(f"{GRAY}  Type 1 (yes) or 2 (no){RESET}")


# ----------------------------------------------------------------------------- spinner
SPINNER_FRAMES = ["◜", "◠", "◝", "◞", "◡", "◟"]
SPINNER_VERBS = [
    "Thinking", "Pondering", "Tinkering", "Untangling", "Reading the room",
    "Consulting Byte", "Piping thoughts", "Grepping ideas", "Compiling a plan", "Mulling",
]


class Spinner:
    """`with ui.thinking():` shows an animated status line while the model works."""

    def __init__(self, label: Optional[str] = None):
        self.label = label or random.choice(SPINNER_VERBS)
        self._stop = threading.Event()
        self._thread = None
        self._start = 0.0
        self.enabled = is_interactive()

    def __enter__(self):
        self._start = time.time()
        if self.enabled:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def _run(self):
        previous_mood = pet.mood
        pet.mood = "thinking"
        for frame in itertools.cycle(SPINNER_FRAMES):
            if self._stop.is_set():
                break
            elapsed = int(time.time() - self._start)
            line = (f"\r\x1b[2K{WHITE}{frame}{RESET} {TEXT}{self.label}…{RESET} "
                    f"{GRAY}({elapsed}s · ctrl+c to interrupt){RESET}")
            sys.stdout.write(line)
            sys.stdout.flush()
            self._stop.wait(0.12)
        pet.mood = previous_mood

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
            sys.stdout.write("\r\x1b[2K")
            sys.stdout.flush()
        return False


def thinking(label: Optional[str] = None) -> Spinner:
    return Spinner(label)


# ----------------------------------------------------------------------------- prompt
class PromptBox:
    """Boxed input with a status line, rendered inline right where you type:

        ╭──────────────────────────────╮
        │ > your request               │
        ╰──────────────────────────────╯
          ? /help for commands      normal · sentinel on · (◕‿◕)

    Up/Down walk the session history, Ctrl+C cancels, Ctrl+D quits.
    Falls back to plain input() when not attached to a terminal.
    """

    def __init__(self, force_interactive: bool = False):
        self.enabled = PROMPT_TOOLKIT_AVAILABLE and (force_interactive or is_interactive())
        self.history = InMemoryHistory() if PROMPT_TOOLKIT_AVAILABLE else None
        self.app_input = None   # overridable for tests
        self.app_output = None

    def _build_app(self, status: str):
        width = term_width()
        hint = "? /help for commands"
        status_txt = f"{status} · {pet.mini()}" if status else pet.mini()
        gap = max(1, width - 4 - len(hint) - len(status_txt))
        gray = "fg:ansibrightblack"

        buffer = Buffer(history=self.history, multiline=False)
        kb = KeyBindings()

        @kb.add("enter")
        def _submit(event):
            buffer.append_to_history()
            event.app.exit(result=buffer.text)

        @kb.add("c-c")
        def _cancel(event):
            event.app.exit(exception=KeyboardInterrupt())

        @kb.add("c-d")
        def _quit(event):
            if not buffer.text:
                event.app.exit(exception=EOFError())

        text_width = width - 6

        def input_height():
            # Grow the box as the request wraps onto more lines
            return Dimension.exact(max(1, -(-(len(buffer.text) + 1) // text_width)))

        input_row = VSplit([
            Window(width=1, char="│", style=gray),
            Window(width=3, content=FormattedTextControl([("fg:ansiwhite bold", " > ")])),
            Window(BufferControl(buffer=buffer), width=Dimension.exact(text_width), wrap_lines=True),
            Window(width=1, char=" "),
            Window(width=1, char="│", style=gray),
        ], height=input_height)

        layout = Layout(HSplit([
            Window(height=1, content=FormattedTextControl([(gray, "╭" + "─" * (width - 2) + "╮")])),
            input_row,
            Window(height=1, content=FormattedTextControl([(gray, "╰" + "─" * (width - 2) + "╯")])),
            Window(height=1, content=FormattedTextControl([(gray, "  " + hint + " " * gap + status_txt)])),
        ]), focused_element=buffer)

        return Application(layout=layout, key_bindings=kb, erase_when_done=True,
                           input=self.app_input, output=self.app_output, mouse_support=False)

    def ask(self, status: str = "") -> str:
        if not self.enabled:
            return input(f"\n{GRAY}>{RESET} ")
        print()
        app = self._build_app(status)
        with patch_stdout(raw=True):
            return app.run()


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")
