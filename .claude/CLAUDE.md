# auto-skill

A Claude Code plugin: requests the user repeats across sessions become skills. Read `intent.md` before changing behaviour.

## Commands

```bash
python3 tests/test_find_repeats.py   # all checks; stdlib only, temp folders only
claude plugin validate . --strict    # manifest and skill layout
```

## Layout

- `skills/auto-skill/SKILL.md` tells Claude when to make a skill and how.
- `skills/auto-skill/find_repeats.py` is the read-only transcript scanner.
- `.claude-plugin/` holds the plugin manifest and the one-plugin marketplace.

## Rules for changes

- Test first; every behaviour of the scanner has a check in `tests/test_find_repeats.py`.
- Standard library only, Python 3.9 compatible.
- The scanner never writes files or makes network calls, and never prints a prompt that `looks_unsafe` flags.
- Fixtures are invented. Never commit real prompts or transcripts.
