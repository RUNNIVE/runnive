<p align="center"><img src="assets/ornel.png" width="96" alt="RUNNIVE logo"></p>
<h1 align="center">RUNNIVE</h1>
<p align="center">AI does it once. A macro does it from then on.<br>A free, open-source macro app for Windows that works with AI agents</p>
<p align="center"><a href="https://runnive.com">Website</a> · <a href="README.md">한국어</a></p>

![RUNNIVE turning a Claude Code computer-use log into a macro. The screen is in Korean.](docs/images/app-review.webp)

When Claude Code or Codex operates your screen, it looks at a screenshot and thinks before almost every click.
Doing the same task again tomorrow costs that reasoning again. RUNNIVE reads the computer-use log the agent already left on
your PC and turns it into a macro you can review, edit and replay.

## How it works

1. **Import.** RUNNIVE finds Claude Code and Codex computer-use sessions on this PC and splits them into tasks.
2. **Review.** You choose which steps to keep. Steps with weak evidence, such as bare screen coordinates, are marked for review.
3. **Rehearse.** Check the order and conditions without clicking anything.
4. **Replay.** Clicks, typing and screen checks run locally and do not call a model.
5. **Ask only when needed.** A step you mark as a decision asks a connected AI or a person, then continues from the answer.

You can also record a macro yourself and never use AI. Image search, text search (Windows OCR), UI element names, conditions,
loops, variables, schedules, failure summaries and version history work the same way for both.

## Limits

- Windows only. The app is written in Korean first, and the English UI is still being checked.
- Not every imported step can be replayed as it is. Some need your review, and a large change in the screen can break a macro.
- Decision steps do use AI, so a macro that contains them is not free of model calls.
- We have not published a token-savings benchmark yet, so this page does not quote a number.

## Install

**[Download the test release](https://github.com/RUNNIVE/runnive/releases)**. It is a pre-release that has been checked on one Windows 11 PC only, so
try it on something unimportant first.

1. Under **Assets** of the newest release, download the file ending in `windows-x64.zip`.
2. Extract the whole ZIP, then open `Ornel.exe` in the `RUNNIVE` folder.
3. Press F10 to stop a macro.

The file is not signed, so Windows may show a warning. Check that its SHA-256 matches the one on the release page before you
open it.

You need Windows 10 (2004 or later) or Windows 11, x64, and the
[WebView2 runtime](https://developer.microsoft.com/microsoft-edge/webview2/) (included in Windows 11).

### Run from source

Tested with Python 3.14.

```powershell
git clone https://github.com/RUNNIVE/runnive.git
cd runnive
python -m venv .venv
.venv\Scripts\python -m pip install --no-deps -r requirements-lock.txt
.venv\Scripts\python main_app.py
```

Keep `--no-deps`. Without it, pip also installs components that are left out of the app on purpose (see `Ornel.spec`).

### Tests

```powershell
.venv\Scripts\python -m pip install pytest==9.1.1 httpx==0.28.1
.venv\Scripts\python -m pytest tests
```

The UI tests need [Node.js](https://nodejs.org). Some tests read the screen and briefly open windows, so leave the PC alone
while they run.

## Connect an AI agent

RUNNIVE includes a local MCP server for Claude Desktop, Claude Code, Codex and other MCP clients. Agents can find, create, test and
run macros, and running a macro for the first time needs your approval. See [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md) (Korean).

## Privacy and security

Macros and settings stay on your PC. There is no account and no telemetry. Data leaves the PC only through features you turn on,
such as AI connections and remote alerts, or when a macro opens a website. To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Project status

This is a one-person project with no warranty and no promised support. Bug reports and ideas are welcome in
[Issues](https://github.com/RUNNIVE/runnive/issues/new/choose), but a reply is not guaranteed. Pull requests are not accepted at the moment, but you are
welcome to fork. The internal name Ornel remains in the executable, the data folder and the code.

## License

Copyright (C) 2026 ORNel. Licensed under [GPL-3.0-only](LICENSE), with an additional permission described in
[NOTICE.md](NOTICE.md). The RUNNIVE name and logo are not covered. Components are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
