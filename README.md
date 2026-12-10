# Tele-Shell v9.3.0
### An autonomous AI agent that turns natural-language intent into terminal execution.

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?style=for-the-badge&logo=python)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20Mac-lightgrey?style=for-the-badge)
![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=for-the-badge)
![Sentinel](https://img.shields.io/badge/Sentinel-ACTIVE-red?style=for-the-badge)

**Manual system administration is dead.**

Tele-Shell is an **autonomous SysOps agent** designed to navigate, repair, and secure complex environments. It translates natural language intent into verified system actions, protects you with **Sentinel 1.5**, and enables secure collaboration via **P2P Encrypted Mesh**.

---

## System Architecture

Tele-Shell leverages a ReAct (Reasoning and Acting) loop, taking natural language intent and generating verifiable terminal commands.

```mermaid
graph TD
    A[User Input / Intent] --> B(Agent Core Router)
    B --> C{Context & Memory Manager}
    C --> D[LLM Engine Gemini / Phi-2]
    D --> E(Command Generator)
    E --> F{Sentinel Guardian}
    F -- Blocked --> G[Risk Warning & Rejection]
    F -- Approved --> H[Terminal Execution Environment]
    H --> I[Terminal Output]
    I --> J{Autonomous Loop Active?}
    J -- Yes --> C
    J -- No --> K[Final Output to User]
```

---

## Why Tele-Shell? (Key Features)

### 1. Full Autonomy
By appending the `--auto` flag, Tele-Shell transitions into a fully autonomous agent. It executes steps, reads terminal outputs, realizes what went wrong, fixes its own mistakes, and loops until the task is fully complete. This leverages an advanced feedback loop that allows the LLM to reflect on its execution state before taking the next step.

### 2. Adaptive Operating Modes
Tasks require different heuristic approaches. The agent's mindset can be instantly switched based on your requirements:
- **`fixer`**: Focuses exclusively on system repair and troubleshooting. It isolates the fault and repairs it sequentially.
- **`lightning`**: Optimizes the thought process for rapid command execution, reducing reasoning overhead.
- **`eco`**: Trims context overhead and preserves token limits without sacrificing core functionality.
- **`normal`**: The default balance of deep reasoning and actionable output.

### 3. Safe Execution: Undo & Sentinel 1.5
- **1-Click Rollback (`undo`)**: Tele-Shell automatically backs up any file it edits via an internal state manager. Type `undo` to restore it instantly.
- **Sentinel Risk Intelligence**: A background guardian heuristic. It evaluates generated commands against a destructive-action database and blocks hidden prompt injection attacks when reading untrusted files. Run `sentinel report` to view risk metrics.

### 4. Multi-Modal Context & Vision
- **Conversation Chain Memory**: Maintains a rolling context window of the exact input and output of the last 5 actions to make logical connections across multi-step procedures.
- **Vision Integration (Ctrl+Shift+Z)**: Allows the agent to interpret visual errors or UI states by taking an instant screenshot and passing the encoded frame to the multimodal model.

### 5. The Sleepless Watchdog (`--watch` + `--force`)
Initialize a background system monitor: `--watch if CPU usage is over 90%`. Tele-Shell will quietly monitor and alert you based on system telemetry. 
If initialized with `--force`, the agent will automatically switch to `fixer` mode and attempt to resolve the issue autonomously upon trigger.

### 6. E2E Encrypted P2P Terminal Sharing
Run `share start` via Tele-Shell's P2P network, and another node can connect via `share connect IP`. Every helper must present the host's one-time authentication code (8 characters, CSPRNG-generated), and helpers that keep failing are temporarily banned. With `share encrypt on` on both sides (same key), every message, command and file chunk is wrapped in authenticated Fernet encryption (AES + HMAC); peers without the key can neither read nor forge traffic. Remote commands are always held for the host's approval.

### 7. Ultimate Privacy: Local Mode
Run `switch offline` to download and initialize the Microsoft Phi-2 model. This runs entirely on your local machine, ensuring a 100% air-gapped privacy mode, though with reduced reasoning capabilities compared to cloud-hosted models.

---

## Quick Install

```bash
# 1. Clone
git clone https://github.com/Iam-jayant/tele-shell.git
cd tele-shell

# 2. Install dependencies
pip install -r requirements.txt
# Optional, for the local offline model (several GB):
pip install -r requirements-offline.txt

# 3. Add your Gemini API key
cp .env.example .env        # then put your key in .env

# 4. Run
python teleshell.py
```

Run the test suite with `pip install -r requirements-dev.txt` then `python -m pytest tests`.

The interface is a monochrome terminal UI: a welcome card, a boxed prompt with a live status line, a permission box before anything runs, and Byte, a small pixel pet whose mood follows how your session is going (`/pet`). Type `/help` for every command.

---

## Command Reference

| Category | Command | Description |
| :--- | :--- | :--- |
| **Autonomy** | `[your request] --auto` | Fully autonomous loop until task completion. |
| **Safety** | `undo` | Revert the last file modification made by the agent. |
| | `--safe` / `--show` / `--force` | Block dangerous commands / Preview only / Skip the confirmation prompt. |
| **Sentinel** | `sentinel status` / `on/off` | View risk metrics and health score. |
| | `sentinel report` | Generate a detailed markdown security report. |
| **Watch** | `--watch <condition>` | Create a background system monitor. |
| | `watch list` / `stop <ID>` | View active monitors or stop them. |
| **Modes** | `normal` / `eco` / `lightning` / `fixer` | Change AI behavior dynamically. |
| **P2P Sharing** | `share start` / `connect <IP>` | Host or join a secure encrypted terminal session. |

---

## Privacy & Telemetry

I built Tele-Shell with user privacy and security at its core. While the system collects anonymous telemetry (like success rates and error counts) to help me improve the agent's logic, I never collect your code, file contents, command text, or any personal data. My only goal is to build a reliable tool, not to sell or distribute your information.

If you prefer to operate entirely off the grid, you can disable this telemetry at any time by running: `telemetry off`. Telemetry is never sent while offline mode is active.

**Made with ❤️ by Jayant**
