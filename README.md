<p align="center">
  <img src="docs/card.png" alt="Skydiving Windows: a blue glass cloud with a pointer, and the line 'Talk or type. It sees your screen, clicks and types for you, and shows you things right on the desktop.'" width="860">
</p>

# Skydiving Windows

<p align="center">
  <a href="https://github.com/morningstarnasser/skydiving-windows/releases/latest"><img src="https://img.shields.io/github/v/release/morningstarnasser/skydiving-windows?label=download" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/morningstarnasser/skydiving-windows" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4" alt="Windows 10 and 11">
</p>

A desktop assistant for Windows that you talk or type to. It looks at your screen, clicks and types for you with a pointer of its own, writes and draws on top of your desktop, and stays quiet unless it has something you need to know.

<p align="center">
  <img src="docs/demo-web.gif" alt="Screen recording: the request 'Search Wikipedia for the Matterhorn and tell me how high it is' is typed into the composer; the pointer clicks the search box, the article opens and scrolls, the answer appears under the cloud; a second request draws a red circle around the elevation on the page." width="860">
</p>

This is a screen recording of a real run, not an illustration: two typed requests, one after the other, in a browser window with a fresh profile. The first searches Wikipedia and answers under the cloud; the second ("Circle the elevation on the page.") draws on top of the page. [Full-size video (MP4)](docs/demo-web.mp4).

<p align="center">
  <img src="docs/demo-calculator.gif" alt="Screen recording: the calculator opens, the assistant's own pointer clicks 1, 2, 8, times, 7 and equals, and the calculator shows 896." width="720">
</p>

"Open the calculator and click its buttons to work out 128 times 7." The pointer that clicks is the assistant's own. [Full-size video (MP4)](docs/demo-calculator.mp4).

How the recordings were made: version 2.3.2 run from source on Windows 11 on 24 December 2026, on the direct route through an OpenAI-compatible gateway. They play at real speed; the start and end are cut and the taskbar is cropped. Other windows and the desktop icons were hidden for the recording.

> **Not affiliated with OpenAI.** This is an independent open-source project. Its behaviour is modelled on what OpenAI has shown publicly of its "Skydive" feature in ChatGPT; it contains no OpenAI code or assets and does not talk to the Skydive service. "Skydive" and "ChatGPT" are OpenAI's names.

## Quick start

1. Download `SkydivingWindows-Setup.exe` from the [latest release](https://github.com/morningstarnasser/skydiving-windows/releases/latest) and run it. No Python and no administrator rights needed.
2. Give it a model that can read images. You choose where your screen goes:
   - **Local, no account:** a running [Ollama](https://ollama.com) with a vision model is found automatically, and with it nothing leaves the PC.
   - **A tool you already use:** a signed-in Codex, Claude Code, Antigravity, Kimi or Gemini command-line tool is found automatically.
   - **An API key:** any OpenAI-compatible API or NVIDIA (NIM).
3. Press `Ctrl+Alt+I` and type, for example, "Open the calculator and work out 128 times 7."

The continuous voice session needs an `OPENAI_API_KEY`. Without one you can still type, or dictate one request at a time. Details are in [Install](#install) and [Set up a model](#set-up-a-model); read [Privacy and safety](#privacy-and-safety) before using it on a PC with sensitive data.

## Contents

- [Quick start](#quick-start)
- [What it does](#what-it-does)
- [How it behaves](#how-it-behaves)
- [How it works](#how-it-works)
- [Install](#install)
- [Set up a model](#set-up-a-model)
- [Using it](#using-it)
- [Settings](#settings)
- [Memory and notes](#memory-and-notes)
- [Privacy and safety](#privacy-and-safety)
- [Limits](#limits)
- [Tests](#tests)
- [Project layout](#project-layout)

## What it does

| | |
|---|---|
| **Voice session** | Opens with a shortcut and listens at once. No push-to-talk. Typing and talking can be mixed. |
| **Acts on your screen** | Clicks, drags, scrolls, types (including umlauts and other non-ASCII text), presses shortcuts, opens programs and web pages. |
| **Creates files and projects** | Writes folders and files directly (`@folder`, `@file`) instead of typing code into an editor, then opens the result in the editor or browser. Only inside your own folders, and it never overwrites a file it did not create. |
| **Sees all monitors** | Every display goes into one picture; it works on whichever monitor the task needs. |
| **Its own pointer** | A pointer leaves the cloud, flies to the target, works and returns. Your mouse pointer stays where it is. |
| **Writes and draws on the desktop** | Circles, arrows, boxes, labels and large notes on a click-through layer, to point things out or answer you. |
| **Stays out of your way** | Says nothing after a finished task. Pauses the moment you touch mouse or keyboard. |
| **Remembers** | Long-term memory with [mem0](https://github.com/mem0ai/mem0) and optional look-ups in your own notes folder. |
| **Several agents** | A direct OpenAI-compatible API route, plus the Codex, Claude Code, Antigravity, Kimi and Gemini command-line tools, local Ollama models, or your own command. |

<p align="center">
  <img src="docs/demo_typing.png" alt="The glass composer with a typed request" width="32%">
  <img src="docs/demo_working.png" alt="The cloud with a status pill saying 'Working out 128 × 7' while the pointer presses calculator keys" width="32%">
  <img src="docs/demo_answer.png" alt="The answer '128 × 7 = 896' shown as a note under the cloud" width="32%">
</p>

These three stills are rendered by `tools/make_media.py` from the application's own drawing code (panel, cloud, pointer, notes), on a drawn backdrop. They illustrate the interface; the recordings at the top show real runs.

## How it behaves

These rules are deliberate. Most are enforced in code and covered by tests; the ones about judgement (not destroying your state, following context) are instructions to the model and were checked by hand on real tasks.

- **It acts instead of talking.** After a task that simply worked it writes and says nothing: no "done", no "sure". It speaks up only for an answer, a result, a problem that stops it, or a question back.
- **Answers are text on the screen.** Spoken replies exist as an option and are off by default.
- **You always come first.** Touch the mouse or keyboard and it drops the command in flight, releases any held keys, shows "Paused, over to you", and waits until you have been idle for 1.5 seconds. Then it takes a fresh look and carries on.
- **It keeps listening while it works.** Say or type a correction ("no, the other one", "make it blue") and it goes straight into the running task: the step in flight is cut short and replanned.
- **"Wait" and "continue".** "Wait" or "hold on" holds the task; "continue" or "go ahead" releases it. "Slower" and "faster" change the pace.
- **It does not destroy your state.** "Open Google Flights" means a new tab in the browser you are using, not replacing your page. A program that is already running is brought to the front instead of being started again. Nothing you did not mention is overwritten or closed.
- **It looks first.** "Play the first song" on an open YouTube page is one click on that page, not a new tab and a search. In a voice session your own words reach the working model unchanged; the speech model, which cannot see the screen, is told not to add steps.
- **It knows your programs.** The names from the Start menu go to the speech model, so a name that was heard slightly wrong ("Clued") still opens the program that exists (Claude). Programs are closed and brought to the front with their own commands (`@close`, `@switch`), the regular way, so a program can still ask about unsaved work.
- **It follows context.** "And now divide that by two" refers to the last calculation; "search for cat videos" on an open YouTube page searches YouTube. Each request carries the last six requests of the session and the title of the window in front.
- **Review pause.** Before the one click that sends, pays, publishes or permanently deletes, it marks the target with a ring and waits four seconds. Move the mouse in that time and it does not click.
- **It ignores the room.** Talk that is not addressed to it gets no reply.
- **It shows what it is doing.** While working, the pill under the cloud names the activity ("Searching flights to Basel"), not a generic "Working".
- **A question stays until you react; information leaves by itself** after twelve seconds or when the next action starts.

## How it works

```mermaid
flowchart LR
    You([You]) -- voice --> RT[Realtime speech model]
    You -- typing --> Panel[Panel and composer]
    Panel --> Loop
    RT -- "act: keys, typing, open, notes" --> Input
    RT -- "screen: anything that needs eyes" --> Loop[Working loop]
    Loop -- screenshot of all monitors --> Vision[Vision model]
    Vision -- "@click, @type, @draw ... as they stream in" --> Loop
    Loop --> Input[SendInput: pointer and keyboard]
    Loop --> Overlay[Overlay: pointer, drawings, notes]
    Loop <--> Memory[(mem0 and notes folder)]
    Hooks[Input hooks] -- you touched mouse or keyboard --> Loop
```

Two models share the work:

1. **A realtime speech model** hears you continuously, decides whether you are talking to it, and handles what needs no eyes: single key presses, typing into the focused field, opening a program, writing a note on the screen.
2. **The working loop** handles everything that needs to see. It captures the screen, sends it with the request to a vision model, and executes the reply line by line *while it is still streaming in*. The model answers in a small command language:

```
@status Searching flights to Basel
@click 640,410
@type Zürich
@key enter
@draw circle 900,300,40
@confirm 1180,720: Send e-mail
@done
```

Plain lines are text for you; lines starting with `@` are commands. A sentence that merely sounds like a command ("Click the red button") is never executed. Coordinates are pixels in the screenshot the model received and are mapped back to physical screen pixels.

Why two models: measured during development, the realtime speech model missed click targets by more than 100 pixels, while the vision model on the same screenshots hit within 2 pixels, on the main and on secondary monitors. Each step of the working loop costs about two seconds of model time, so the loop is told to put a whole plan into one reply and to look again only when the outcome cannot be predicted.

Your own input is told apart from the assistant's by Windows itself: low-level input hooks see every event, and events injected with `SendInput` carry a flag that real devices do not.

## Install

**With the setup (no Python needed):** download `SkydivingWindows-Setup.exe` from the [latest release](https://github.com/morningstarnasser/skydiving-windows/releases/latest) and run it. It installs for the current user only (no administrator rights), adds Start menu and desktop shortcuts and an uninstall entry. The file is not code-signed, so Windows SmartScreen shows a warning on the first start ("More info" → "Run anyway"); compare the SHA-256 from the release notes first.

**From source.** Requirements: Windows 10 (2004 or later) or Windows 11, Python 3.11 or newer. Developed and tested with Python 3.14 on Windows 11.

```
git clone https://github.com/morningstarnasser/skydiving-windows
cd skydiving-windows
python -m pip install -r requirements.txt
start_iris_pc.bat
```

`start_iris_pc.bat` installs missing packages on the first run and then starts the app without a console window. A cloud appears at the top centre of the main screen and an icon in the notification area. On the first start an introduction walks through agent, microphone and screen checks, and the shortcut.

`python iris_pc.py --smoke` prints what the app finds on the PC (agents, monitors, microphones) without opening a window.

**Updates (from 2.4.0).** Once a day the installed app asks GitHub whether there is a newer release. If there is, a note appears under the cloud once, and for as long as the update waits a small badge with a down arrow sits on the cloud (from 2.4.1). A click on the badge, or "Update to x.y.z" in the menu of the notification-area icon, installs it. Nothing is installed without that click. The app then downloads the setup, compares its SHA-256 with the one the release states, and only starts it if they match; the setup replaces the program and starts it again, and your settings and memory stay. "Check for updates" in the same menu asks at once. The daily check can be switched off under Settings → General. A copy run from source is updated with `git pull`; there the menu entry opens the release page instead.

## Set up a model

The app needs at least one model that can read images.

**Direct route (fastest).** Any OpenAI-compatible chat API. Set these environment variables before starting:

| Variable | Meaning |
|---|---|
| `OPENAI_API_KEY` | Key for `api.openai.com`. Also used for the voice session. |
| `IRIS_API_BASE` | Optional. Base URL of another compatible endpoint, for example a gateway or a local server (`http://127.0.0.1:8000/v1`). |
| `IRIS_API_KEY` | Optional. Key for `IRIS_API_BASE`, if it differs from `OPENAI_API_KEY`. |

The floating controls use tinted glass and respect the Windows transparency setting at launch. The × stops the session and hides the compact composer and cloud. Use the Iris button in the taskbar, the notification area icon or Ctrl+Alt+I to bring it back. The taskbar button is there from 2.5.0: it opens the composer, and "Close window" in its menu stops the session and hides the cloud without ending the app. Drawings disappear after six seconds. Notes and pending confirmations stay visible.

The direct API groups models by provider and family, newest versions first. Opening the composer on the direct route refreshes the model list in the background if it is at least a minute old. The editor accepts keystrokes as soon as it appears. Screen capture uses Windows GDI and Qt scaling with a Pillow fallback, preserving the selected monitors and their coordinates.

Then pick a vision-capable model from the list under Settings → Agents. The choice takes effect at once. "Automatic" always uses the newest suitable model. The list is fetched from the API every time the settings open and once a minute after that; models that disappear upstream leave the list, new ones appear. If the chosen model is gone, the newest of the same family takes over.

**NVIDIA (NIM).** Set `NVIDIA_API_KEY`, or put the key into `%USERPROFILE%\.config\nvidia\api.key`. The model list is fetched live. NVIDIA does not say which models accept pictures, so the app tries each new one once, with a tiny blue square and, if that is refused, with text alone. A model that answers text but gets no picture is still usable: the app then hands it **the screen in words** instead of the screenshot, namely the controls of the window in front and of the taskbar with their names (UI Automation) and every readable line on screen (Windows' own text recognition), each with the point to click. Describing the screen takes about a third of a second. "Automatic" uses the fastest model that takes pictures, otherwise the fastest that answers text, preferring models built for pictures; pictures are used again by themselves once NVIDIA accepts them. Measured on 23 December 2026, while NVIDIA refused every picture: Nemotron 3 Nano Omni and Nemotron 3.5 Super VL named the exact point of taskbar buttons and read the clock correctly, at 2 to 10 seconds per step. What has neither a name nor text (a drawing, a photo, an unlabelled icon inside a web page) is invisible this way, and whole tasks driven by the real pointer have not been measured with it.

**Command-line agents.** If `codex`, `claude`, `agy`, `kimi` or `gemini` are installed and signed in, the app finds them and lists them under Settings → Agents. They take about ten seconds per step because each step starts the tool anew.

**Local models.** A running [Ollama](https://ollama.com) with a vision model is detected automatically.

**Your own command.** Any program that reads the prompt on standard input and prints the reply; `{image}` in the command line is replaced by the screenshot path.

If the chosen agent fails outright, the app moves on to the next signed-in one (can be switched off). When a model's quota is used up, the app first switches to another model on the same direct route and leaves the exhausted one out for up to ten minutes; with the fallback switched off it stops and tells you.

**Voice session.** Uses OpenAI's Realtime API with `OPENAI_API_KEY`. Without a key, the microphone button records one request at a time and transcribes it with a web speech recogniser instead.

## Using it

| Action | How |
|---|---|
| Start a session | `Ctrl+Alt+I`, a click on the cloud, or the notification-area icon. It listens at once. |
| End the session | The same shortcut, the stop button, `Esc` twice, or saying "hang up". |
| Type instead of talking | Write into the composer and press `Enter`. `Shift+Enter` adds a line. |
| Mute the microphone | The microphone button or `Ctrl+D`. |
| Hide the composer but keep listening | `Esc`. |
| Stop the running task | Say "stop", press the stop button, `Ctrl+Shift+.`, or `Esc` twice within 0.6 seconds. |
| Hold and release a task | "Wait" / "continue". |
| Earlier requests | Arrow up in the composer. |
| Remove drawings | Ask for it ("get rid of that") or use the notification-area menu. They stay until then. |
| Settings, session log, updates, quit | Right-click the notification-area icon. |

Things to try:

- "What is on my screen right now?"
- "Open the calculator and work out 128 times 7." Then: "And now divide that by two."
- "Open PowerShell and tell me how much space is free on drive C."
- "Circle where I change the volume."
- "Search Google Flights for a one-way flight from Zurich to Istanbul on the 15th. Do not book anything."
- "Write that in red. Bigger. Get rid of it."

## Settings

| Section | What you can set |
|---|---|
| **General** | Shortcuts for open and stop, whether the cloud is always shown, start at sign-in, daily update check, interface language (English, German), colour scheme (light pink by default, blue or pink), custom instructions sent with every request. |
| **Agents** | Agent, model per agent, reasoning effort on the direct route, own command, automatic fallback, step limit and time limit per step. |
| **Voice** | Session or single request, listen on open, spoken replies, voice, how the end of a sentence is detected, speech language, microphone, cue tones. |
| **Control** | Whether the assistant may click and type at all, own pointer or system pointer, pointer size, action speed, wait time after you take over, review pause, which screens it sees, picture size, whether it sees its own windows. |
| **Recordings** | Save the screenshots of every step and a log per task. Off by default. |
| **Memory** | Memory on or off, mem0 or a plain note list, what is remembered, clear memory, notes folder. |
| **Developer** | Show the introduction again, open the session log and the data folder. |

Settings live in `config.json` next to the app; data (database, memory index, last screenshot, recordings) in `data/`. Both are excluded from version control.

## Memory and notes

- **mem0 (default).** After every finished task mem0 distils what will be useful later (preferences, accounts, routines) and merges it with what it knows. Up to 30 memories are all handed to the model; beyond that, the ones that fit the request are found by meaning. The vector index (Qdrant, on disk) stays on your PC and the embeddings come from a local Ollama model (`ollama pull bge-m3`). Only the distilling step runs through the direct API. mem0's own usage telemetry is switched off. If mem0, Ollama or the API key is missing, the app falls back to a plain note list.
- **Notes folder.** Point Settings → Memory at a folder of Markdown notes, for example an Obsidian vault. The assistant can look things up there and create new notes in an `iris` subfolder. It never changes existing notes and runs no git commands. Folders and files whose names look like credentials are skipped, and secret-looking values in the text it reads are blanked out before anything reaches a model. The search is by keyword, with rare words weighted higher; it is not a semantic search.

## Privacy and safety

Read this before you use it on a PC with sensitive data.

- **Screenshots go to the model you choose.** Each step sends a picture of your screen, by default of all monitors, to that model's provider. Anything visible is included. With a local Ollama model nothing leaves the PC.
- **In a voice session, microphone audio goes to the realtime speech model** for as long as the session is open.
- **The assistant's own windows are excluded from the screenshots** by default (Windows display affinity).
- **Viewing the PC through VNC or another screen-sharing tool?** Those tools transmit screen captures, so with the default above the cloud, the composer and the drawings are missing from what you see, although they are open on the PC. Switch on Settings → Control → "The agent also sees Iris itself" (`"see_iris": true` in `config.json`). The model then sees the cloud and the composer in its screenshots too.
- **It can do whatever you can do with mouse and keyboard.** The review pause, the pause when you take over, the double-`Esc` stop and the "may click and type" switch are safeguards, not guarantees. A model can misread a screen and click the wrong thing. There is no second model checking each action.
- **Nothing is recorded unless you switch recordings on.** The session log (requests, commands, replies) is kept in the local database and can be cleared.
- **Program names.** In a voice session the names of the programs in your Start menu are sent to the speech model so that spoken names can be matched. Set `"live_app_names": false` in `config.json` to switch that off.
- **Files.** It can create folders and files below your user folder. `AppData`, the Start menu and the folders `.ssh`, `.codex`, `.claude` and `.config` are refused, as is everything outside your user folder.
- **No telemetry.** The app contacts only the model endpoints you configure, Google's web speech recogniser if you use single-request dictation, and GitHub for the update check. That check reads the public list of releases and sends no identifier, no version number and nothing about your PC; GitHub sees your IP address, as with any download. It can be switched off.
- **Updates are not code-signed.** The app verifies the SHA-256 of a downloaded setup against the release before starting it. That proves an intact download from this repository, not who built it. An update is only ever started by your click.

## Limits

- **One screenshot per step, not live video.** It acts after you finish a sentence, not while you are still speaking, and each step takes about two seconds of model time.
- **Windows has one mouse pointer.** With the assistant's own pointer, the real pointer jumps to the target for the instant of a click and back. Menus that only stay open while hovered can close; switching to the system pointer in Settings → Control avoids that.
- **Loudspeakers.** With spoken replies on and no headphones, you need to speak a little louder to interrupt, because the microphone also hears the reply.
- **The direct route was developed against an OpenAI-compatible gateway.** Use against `api.openai.com` follows the same protocol but has not been tested by the author.
- **Typing speed.** Text is typed at 12 ms per character. Faster typing lost characters in the Windows 11 editor in about half of the measured runs; from 8 ms on, 15 of 15 runs were clean.
- **Standing orders** ("from now on, whenever I snap my fingers, press send") are not implemented as background tasks.
- **Dependencies.** `osv-scanner` currently reports one medium finding in Pillow 13.0.0 (GHSA-rr9w-vmjp-9cg9, CVSS 5.7) with no fixed version available.

## Tests

```
python -m pytest                 # 183 tests, about a minute and a half
python -m pytest -m live         # real agents; needs their sign-ins and network
python tests/render_shots.py     # every view as PNG into data/shots
python tools/make_media.py       # regenerate docs/card.png and docs/demo.gif
```

The end-to-end tests start the real application with real windows, real screenshots and the real global shortcut. Only the agent is replaced by a script (`tests/fake_agent.py`), and pointer and keyboard are recorded instead of moved. Tests marked `desktop` use real devices: one clicks and types into a test window, one opens the microphone. The voice session is tested against a stand-in server that speaks the realtime protocol. Every test runs in its own folder (`IRIS_HOME`), so your settings stay untouched.

Three scripts exercise real models on the real desktop and are meant to be run by hand: `tests/live_call_selftest.py` (a spoken session: task, silence afterwards, question, immediate action, ignoring room talk, stopping mid-task, hanging up), `tests/everyday_selftest.py` (calculator, editor, PowerShell, browser, flight search, follow-up requests) and `tests/voice_selftest.py` (single-request dictation). They open programs and move the pointer.

## Project layout

```
iris_pc.py            entry point (--smoke, --settings, --onboarding)
iris/app.py           wires panel, overlay, working loop, voice, shortcuts, tray
iris/engine.py        the working loop: screenshot -> model -> commands -> screenshot
iris/commands.py      the command language between model and app
iris/realtime.py      voice session with the realtime speech model
iris/agents.py        finding agents, model lists, running and cancelling a turn
iris/control.py       SendInput, input hooks, opening programs, foreground handling
iris/capture.py       screen capture across monitors, coordinate mapping
iris/sight.py         the screen in words, for models that get no picture
iris/voice.py         single-request recording, transcription, cue tones, speech
iris/brain.py         long-term memory on mem0
iris/vault.py         look-ups and new notes in a notes folder
iris/updates.py       looking for a newer release, checking and starting its setup
iris/store.py         tasks, session log and notes in SQLite
iris/i18n.py          interface language (English default, German)
iris/ui/              panel, overlay, settings, introduction, log window, artwork, colours
tests/                unit, end-to-end and live tests, self-test scripts
tools/make_media.py   renders the card and the demo animation
```

The internal package name is `iris`; that was the project's working title.

## Feedback and contributing

Questions and ideas go to [Discussions](https://github.com/morningstarnasser/skydiving-windows/discussions), bugs to [Issues](https://github.com/morningstarnasser/skydiving-windows/issues). How to run the tests and what a change needs is in [CONTRIBUTING.md](CONTRIBUTING.md); how to report a security problem is in [SECURITY.md](SECURITY.md).

## Licence

MIT. See [LICENSE](LICENSE).
