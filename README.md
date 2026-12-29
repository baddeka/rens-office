<div align="center">

# Rens Office

**A tiny pixel-art office where Claude Code agents come up with ideas, build them and review each other's work.**

[![tests](https://github.com/baddeka/rens-office/actions/workflows/tests.yml/badge.svg)](https://github.com/baddeka/rens-office/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
[![MIT licence](https://img.shields.io/badge/licence-MIT-2bb673)](LICENSE)
![Runs on a Claude subscription](https://img.shields.io/badge/runs%20on-Claude%20Code-d97757)

[Русская версия](README.ru.md)

![The office at work: idearen hands an idea to frontren, frontren builds the page, checkren reviews and approves it](docs/office.gif)

</div>

You give the office a topic. **idearen** suggests a few things worth building, **frontren** or
**backren** builds the one you pick, and **checkren** reviews it and sends it back until it's right.
You watch all of it happen at their desks, and the last word is yours: look at every changed line,
throw work away, or undo a task you accepted last week.

It runs on your own computer, through [Claude Code](https://code.claude.com) and the subscription you
already have (Pro or Max). No API key, no server, no account anywhere else.

## Getting started

One line installs everything and opens the office.

**macOS or Linux**, in Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/baddeka/rens-office/HEAD/install.sh | sh
```

**Windows**, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/baddeka/rens-office/HEAD/install.ps1 | iex
```

It installs what's missing (Git on Windows, [uv](https://docs.astral.sh/uv/), which brings its own
Python, and Claude Code), puts the office in a `rens-office` folder in your home folder and adds a
**Rens Office** shortcut: on the desktop and in the Start menu on Windows, on the desktop on a Mac, in
the applications menu on Linux. Then it asks you to sign in to Claude once and opens the office. The
scripts are short, so you can read them first: [install.sh](install.sh), [install.ps1](install.ps1).

From then on, start it from the shortcut. When a new release is out, it shows what changed and asks
before updating.

**Your Claude account.** Everyone signs in with their own Claude account (Pro or Max; no API key),
and the agents' work counts against that account's limits. Claude Code does the sign-in and keeps it on
your computer. The office never sees or stores it; it only asks Claude Code whether someone is signed
in, and says so at the top of the page if nobody is.

**Already cloned the repo?** Double-click `Rens Office.bat` on Windows or `Rens Office.command` on a
Mac, or run `./rens-office.sh` on Linux. With pip it's `pip install -e .` and then `rens-office --open`.

Nice to have, not required:

- **Chrome, Edge or Chromium.** The office opens what the agents build in it, takes screenshots for you
  and for the reviewer, and catches a broken page before the review.
- **Node.js 22+.** frontren then designs with [Taste Skill](https://github.com/Leonxlnx/taste-skill),
  which won our own design bake-off. It's downloaded once (about 40 MB) on the first start.

## How it works

![The office by day: four desks, the page frontren built, checkren's verdict and the log](docs/office.png)

1. **Get ideas.** Write a topic for idearen. It looks at your project, checks what already exists and
   comes back with 3 to 5 ideas, each with a pitch, a scope, a full brief and who should build it.
2. **Hand one over.** A sticky note flies to frontren's or backren's desk. Or skip the ideas and write
   a task yourself.
3. **Watch it get built.** The developer works in the project's folder: it writes files, runs
   commands and tests, and its speech bubble tells you what it's doing. When it touches a page, the
   office opens it in a browser and shows you desktop and phone screenshots.
4. **Call checkren.** It reads the whole change, runs your checks, looks at the screenshots and gives
   a verdict. Notes go back to whoever built it, who still remembers the task.
5. **Accept, or throw it away.** "What changed" lists every file and line. Accept, and the work is
   committed to git and the next task starts from there. Throw it away, and the files go back to how
   they were before the task; you can bring the work back until you give the next one.

Turn on **Autopilot** and steps 2 to 4 run by themselves, up to a number of rounds you choose. The
result waits for you to accept it, unless more tasks are in the queue.

## The team

| | Does | Leans on |
|---|---|---|
| **idearen** | Proposes what to build and writes the brief | brainstorming, a quick market check, briefs a developer can build from without questions |
| **backren** | Data, APIs, logic | API design (it keeps `API.md` for frontren), data models, [Ponytail](https://github.com/DietrichGebert/ponytail) to keep changes small |
| **frontren** | Pages, components, the look | [Taste Skill](https://github.com/Leonxlnx/taste-skill) or its own design skills, ready-made UI kits and icons, real interface copy, following a screenshot or a Figma file |
| **checkren** | Reviews and never edits | edge cases, test quality, frontend and design review, [Cloudflare's security audit](https://github.com/cloudflare/security-audit-skill) |

Both developers also use four skills from [Superpowers](https://github.com/obra/superpowers):
test-driven development, systematic debugging, verification before completion and receiving code
review. Click any agent to open its drawer with its skills, what it's doing, and its model.

![frontren's drawer: model and effort, and its skills](docs/drawer.png)

Skills are plain `SKILL.md` files in `office/skills/`, loaded only into that agent's runs. Drop a new
folder in and the agent picks it up.

## More things it does

**A list for the night.** Put a few tasks in the queue, and each one starts when you accept the one
before it. With Autopilot on, the office works through the whole list by itself: it accepts what
checkren approves, one commit per task, and leaves the last one for you. If checkren isn't satisfied
within the rounds you allow, the list stops there and waits. Keep the computer awake.

![The queue: three tasks waiting while backren works, with Autopilot on](docs/queue.png)

**Questions instead of guesses.** When a task could mean clearly different things, the developer
raises a hand and asks, with a few answers to pick from. Click one, write your own, or leave the choice
to them. With Autopilot on they don't ask: they choose, and tell you what they chose.

![backren raises a hand: a question with three answers to pick from](docs/question.png)

**Undo any task.** Accepted tasks stay in a list. Open one to see what it changed, and undo it if it
turned out wrong: only its own changes go, the tasks after it stay, and you can bring it back. When
later work has changed the same lines, the office says so and leaves the files as they are.

**It calls you.** Press the bell at the top, and the office plays a short tune and shows a desktop
notification when work is ready, runs into a problem, or waits for your answer.

**Styles before building.** Tell frontren what the product is (and attach screenshots you like, if
you have them), and it proposes three distinct directions with a palette, fonts and a little preview.
The one you choose goes into the project's `DESIGN.md`, and frontren sticks to it.

![Three style directions from frontren](docs/styles.png)

**A live preview.** After frontren works on a page, the office shows it at desktop and phone size
and lists what's wrong: script errors, files that didn't load, things sticking out on a phone, text
too faint to read. **Open** shows the real page in your browser.

![The preview panel: desktop and phone screenshots of the page](docs/preview.png)

**Projects.** Each project is a folder in `Documents/Rens Projects`. The office remembers where every
project stands (the task, the verdict, the ideas, the log) and picks up where you left off. You can
also open any existing repository; work on a branch of your own, since the office commits there.

**Files.** Attach a design, a PDF brief or a dataset to a task or a topic, or paste a screenshot.

**Figma.** If your Claude Code has Figma connected, put a figma.com link in a task and frontren builds
from that design. It only gets Figma's read-only tools.

**Model per agent.** idearen can think on Haiku while frontren builds on Opus. Your choices and the
language (English or Russian) are remembered.

**Make it yours.** The first time you open the office, you pick each agent's hairstyle, hair color
and skin tone, then the room: walls, floor, the picture on the wall, a rug, a plant, an office cat.
Both can be changed later, from an agent's card and from under the office.

**Day and night.** The office follows your clock. Idle agents read, sketch, juggle or nap; at night
they sleep, and whoever still has work keeps going by the desk lamp.

![The office at night: checkren reviews under the desk lamp](docs/night.png)

## Saving your limits

Every task and review comes out of your subscription limits, so the office tries not to waste them.
The header shows how much of your 5-hour and weekly limits is used.

- If your checks fail, or the page doesn't open, the work goes straight back to the developer without
  spending a review on it.
- A re-review gets the earlier notes and checks each one, instead of starting over.
- Agents run without the MCP servers you've set up elsewhere, so their tool lists don't eat the
  context.
- When a project is reopened, the agents get a short summary instead of resuming a long conversation.
- If the 5-hour limit runs out halfway, the agent waits for it to reset and goes on from the same place
  (this needs a recent Claude Code; Stop ends the wait).

## Safety

The developers run commands on your computer, the same way Claude Code does when you use it
yourself. `--no-bash` turns that off. idearen and frontren read web pages, so treat their briefs as
text from the internet; with Autopilot on, a brief reaches a developer before you've read it.

The office listens only on `127.0.0.1` and refuses requests from other sites. It never pushes, and it
commits every file git doesn't ignore, except `.env` and `.env.local`: keep other secrets in
`.gitignore`. When you accept a task, the project's own pre-commit hook has its say first. Work you
throw away, and a copy of every task you accept, stay in that project's git under `refs/rens-office/`,
off your branches, where a normal `git push` doesn't send them.

Updates come only as tagged releases, never straight from `main`, and only after you've seen what
changed and said yes. `RENS_OFFICE_UPDATE=no` turns the check off, `=yes` skips the question. To
install one exact release, put its tag in the installer's address instead of `HEAD`.

Opening a repository from elsewhere: its `.ai-review.toml` can list commands to run before every
review. The office shows you those commands and runs them only after you allow them, and asks again
when they change outside the office.

## Options

| Flag | |
|---|---|
| `--open` | open the office in the browser once it's up |
| `--projects DIR` | where projects live (default `Documents/Rens Projects`) |
| `--workspace DIR` | open this folder right away instead of the project list |
| `--port N` | default 8000, or the next free one; the preview uses the one after it |
| `--lang en\|ru` | language of the page and the agents (default: the last one you picked; at first, your browser's) |
| `--model M`, `--effort E` | defaults for agents left on *auto* |
| `--no-bash` | developers can't run shell commands |
| `--no-skills` | agents run without the office's skills |
| `--no-preview` | don't open pages in a browser |
| `--host`, `--allow-host` | listen elsewhere, or accept another host name (e.g. Tailscale) |

Checks to run before every review go in the project's `.ai-review.toml`:

```toml
checks = ["python -m pytest -q"]
```

## ai-review

The office's reviewer also works on its own, for any repository or CI:

```bash
ai-review --base main --check "pytest -q"
```

It prints a verdict and exits non-zero on CHANGES REQUESTED. The verdict comes from the code, not the
model: a failing check or any `critical` or `major` note blocks approval. `ai-review --help` lists the
rest, including `--backend api` for running it with an `ANTHROPIC_API_KEY` instead of a subscription
(install that one with `pip install "rens-office[api]"`).

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the tests
(they use a stand-in for Claude, so they're free and work offline).

## Licence

MIT, see [LICENSE](LICENSE). The skills borrowed from other projects keep their own licences, listed
in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
