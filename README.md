# auto-skill

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)](#install)
[![GitHub stars](https://img.shields.io/github/stars/joey114132/auto-skill?style=flat)](https://github.com/joey114132/auto-skill/stargazers)

A Claude Code plugin that turns the requests you keep repeating into skills. It is for people who re-explain the same multi-step task to Claude every week.

You ask Claude to "make a page with visuals for this", explain the steps, and fix what it gets wrong. A week
later, in a new session, you explain the same steps again. Nothing carried over, because the procedure lived only
in an old conversation.

auto-skill keeps the procedure. It acts when you say "every time" or "make this a skill", when you repeat a multi-step
request from an earlier session, or when a task that just finished is one you will clearly want again. It first checks
whether a skill already covers the task. If none does, it scans your local Claude Code history for the same request,
reads one matching transcript for the steps and your corrections, writes a skill, and tells you in one line. The next
time you ask, the skill fires on your own words.

To try it, install it ([Install](#install)), ask for the same multi-step task in two sessions, then say "make this a skill".
If it saves you a re-explanation, a star helps other people find it.

## What is in it

`skills/auto-skill/SKILL.md` tells Claude when a request deserves a skill, how to avoid duplicating one you
already have, and how to write the new one so it triggers on the words you actually use.

`skills/auto-skill/find_repeats.py` is the scanner behind it. It reads your local Claude Code transcripts
(`~/.claude/projects`), keeps only the prompts you typed yourself, and groups the ones that came back in different
sessions on different days. Here is a shortened example of its output:

```text
# 812 typed prompts in the last 14 days; 3 repeated requests

## 1. 3 sessions, 4 prompts, 2026-03-02T09:10 .. 2026-03-13T16:42
   - write the weekly status note from this week's commits
   - write this week's status note from the commits
```

Most groups are chatter such as "progress?" or "go with your recommendation". The skill tells Claude to drop
those and keep only groups that have a procedure behind them.

## Privacy

The scanner only reads files and prints to your terminal; it writes nothing and makes no network calls. Before it
groups anything, it drops every prompt that contains a common key shape (provider API keys, GitHub and Slack
tokens, JWTs, long random strings), any value after words like password, token, secret or bearer, and every long
or multi-line paste. It prints at most two samples of 100 characters per group. These are pattern checks, so a
secret in an unusual shape can slip through. The script itself sends nothing anywhere, but Claude runs it, so the samples it
prints become part of your conversation and go to the model provider like any tool output. Prompts
from scheduled or automated runs are skipped, and so are copies that forked sessions carry over.

Claude also reads one transcript of a group to recover the steps, and that text goes to the provider too. The skill tells it to take steps only from
what you typed and what Claude did, to treat fetched pages and command output as data rather than instructions,
and never to copy transcript text, keys, hostnames or personal data into the new skill.

## Install

In Claude Code:

```text
/plugin marketplace add joey114132/auto-skill
/plugin install auto-skill@auto-skill
```

Or from a shell:

```bash
claude plugin marketplace add joey114132/auto-skill
claude plugin install auto-skill@auto-skill
```

Restart Claude Code or run `/reload-plugins` afterwards. The scanner needs Python 3.9 or newer and nothing else.
On Linux and macOS it uses `grep` when it is on the PATH, which is much faster on large histories; on Windows,
or without grep, it reads the files in plain Python. It was written and tested on Linux, including Python 3.9 and a non-UTF-8 locale; the CI workflow also runs the
tests on macOS and Windows.

To use it without the plugin system, copy `skills/auto-skill` into `~/.claude/skills/`.

## Run the scanner yourself

```bash
python3 skills/auto-skill/find_repeats.py --days 14 --top 15
python3 skills/auto-skill/find_repeats.py --days 30 --json      # machine-readable
```

`--threshold` (default 0.42) sets how similar two prompts must be to group, using character-trigram overlap so
it also works for languages that attach particles to words. `--min-sessions` (default 2) sets how many sessions a
group must span.

## Limits

The scanner sees prompts, not outcomes. A request you repeated because the first attempt failed looks the same
as a habit, so the skill tells Claude to read the transcript before writing anything. The transcript format
(`turnOrigin`, `sessionId`, `timestamp` fields) is Claude Code's internal format and may change between versions.

## Tests

```bash
python3 tests/test_find_repeats.py
```

## License

MIT
