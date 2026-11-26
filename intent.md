# intent

## Why this exists
People repeat multi-step requests to Claude Code across sessions because the procedure lives only in old
conversations. This plugin turns such requests into skills so the third request is one line.

## Success
A request the user typed in two sessions on two days gets a skill (or a better trigger on an existing skill), and
the next session uses it without the user re-explaining. Failure: duplicate skills, skills built from chatter,
or private text copied into a skill.

## Out of scope
Correcting Claude's behaviour (that is CLAUDE.md and rules), observing every tool call, any network service.

## Must not break
- The scanner is read-only and offline.
- Prompts with secret-shaped strings or long pastes never reach output (`tests/test_find_repeats.py`).
- A message fanned out to several sessions in the same minute is not a repeat.
