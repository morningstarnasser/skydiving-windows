# Contributing

Thanks for looking. Bug reports, measurements on other hardware and small fixes all help.

## Before you start

- For a bug, open an issue with the version, the agent and model you used, and what you asked for.
- For a larger change, open a discussion or an issue first, so the work is not wasted.

## Running it from source

```
git clone https://github.com/morningstarnasser/skydiving-windows
cd skydiving-windows
python -m pip install -r requirements.txt
python iris_pc.py --smoke
```

Windows 10 (2004 or later) or Windows 11, Python 3.11 or newer.

## Tests

```
python -m pytest
```

The automated tests replace the agent with a script and record pointer and keyboard instead of moving them, so they are safe to run. Tests marked `desktop` use real devices. `python -m pytest -m live` and the self-test scripts in `tests/` drive real models on the real desktop; run those only when you can leave mouse and keyboard alone.

## What a change needs

- A test for new behaviour, or a note on how you checked it by hand.
- Numbers where a claim is about speed or accuracy. The README states what was measured and what was not; please keep it that way.
- No new dependency without a reason in the pull request.
- Interface text in English and German (`iris/i18n.py`).

## Security problems

Not in a public issue. See [SECURITY.md](SECURITY.md).
