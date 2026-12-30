# Contributing

Thanks for taking a look. Issues and pull requests are welcome, small ones especially.

## Setting up

```bash
git clone https://github.com/baddeka/rens-office
cd rens-office
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # on Windows: .venv\Scripts\pip install -e ".[dev]"
python -m pytest -q
```

The tests use a stand-in for the `claude` command (`tests/fake_claude.py`), so they run offline and
cost nothing. Tests that look at pages in a browser run when Chrome, Edge or Chromium is installed
and are skipped otherwise.

CI runs them on Windows, macOS and Linux, and tries the launchers and installers there for real, in a terminal.
Here `RENS_OFFICE_TRY_LAUNCHERS=1 python -m pytest -q tests/test_launchers.py` does that; it fetches Python packages.

## Where things are

- `office/agents.py` puts the office together from one module per concern; its docstring lists them
  (`team.py` for the agents and their prompts, `build.py`, `changes.py`, `review.py`, `memory.py` and so on).
- `office/server.py` serves the page; `office/static/` is the page and the pixel office. The files are read
  when the office starts, so start it again to see a change in them.
- `office/skills/` holds each agent's skills, as Claude Code plugins.
- `reviewer/` is the review engine, also usable alone as `ai-review`.

## A few habits

- Keep the page dependency-free: plain HTML, CSS and JavaScript. `npm ci && npm run lint` checks it
  with ESLint, as CI does; that is the only use of Node in the repository.
- Every text the page or an agent shows exists in English and Russian (`office/i18n.py`, `office/static/app.js`).
- A change in behaviour comes with a test.
