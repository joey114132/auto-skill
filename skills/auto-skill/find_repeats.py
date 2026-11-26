#!/usr/bin/env python3
"""Find requests you typed in more than one Claude Code session, on more than one day: skill candidates.

usage: find_repeats.py [--days 14] [--min-sessions 2] [--threshold 0.42] [--top 15] [--json] [--projects DIR]

Reads only top-level transcripts (~/.claude/projects/*/*.jsonl; subagent files live in subfolders and are
skipped) and only lines with turnOrigin "human", so scheduled and automated runs drop out. Similar prompts are
grouped by character-trigram Jaccard, which works for mixed-language text where word overlap fails.

Privacy: prompts that contain anything shaped like a secret, and long or multi-line pastes, are dropped before
grouping. Output is stdout only; nothing is written or sent anywhere.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

PROJECTS = os.path.expanduser("~/.claude/projects")
MARK = '"turnOrigin":"human"'
NOISE = re.compile(
    r"<pasted_content[^>]*>.*?</pasted_content[^>]*>|<[^>]+>|\[Image[^\]]*\]|https?://\S+|file://\S+|(?:/[\w.\-~]+){2,}",
    re.S,
)
SKIP = re.compile(r"^\s*(/\S+|ok|go|keep go\w*|continue|yes|no|thanks?)\s*$", re.I)
SECRET = re.compile(r"sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[abpr]-|eyJ[\w\-]{20,}"
                    r"|\b(password|passwd|pwd|secret|token|bearer|api[_-]?key)\b\s*(is|=|:)?\s*[\w\-./+]*\d[\w\-./+]*", re.I)
TAGGED_PASTE = re.compile(r"<pasted_content[^>]*>.*?</pasted_content[^>]*>", re.S)


def normalize(text):
    t = NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", t).strip().lower()


def looks_unsafe(raw):
    """Secrets, and untagged pastes (long or multi-line): a repeated request is short and typed."""
    own = TAGGED_PASTE.sub(" ", raw)
    # a key with slashes (AWS style) has capitals inside words; a path capitalises at most a segment's first letter
    mixed = any(len(re.findall(r"(?<=[a-z0-9])[A-Z]", w)) >= 3 and re.search(r"\d", w)
                for w in re.findall(r"[A-Za-z0-9_\-/+]{24,}", raw))
    return bool(SECRET.search(raw)) or mixed or own.count("\n") >= 3 or len(normalize(own)) > 300


def local_day(ts):
    """Calendar day on this machine. Transcript timestamps are UTC; naive ones are taken as UTC."""
    try:
        d = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return ts[:10]
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone().strftime("%Y-%m-%d")


def grams(t):
    s = t.replace(" ", "")
    return frozenset(s[i:i + 3] for i in range(len(s) - 2))


def human_lines(files):
    """Lines that carry the human marker. grep when available (much faster on gigabytes), else plain Python."""
    # not on Windows: Git's MSYS grep re-parses the escaped quotes in MARK and matches nothing
    if os.name != "nt" and shutil.which("grep"):
        for i in range(0, len(files), 200):
            # -a: one stray byte must not turn a transcript into "binary file matches"; utf-8 whatever the locale says
            out = subprocess.run(["grep", "-a", "-h", "-F", MARK, *files[i:i + 200]],
                                 capture_output=True, encoding="utf-8", errors="ignore", timeout=600).stdout
            yield from out.splitlines()
        return
    for f in files:
        with open(f, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if MARK in line:
                    yield line


def prompts(days, projects=PROJECTS):
    """Yield (session, utc_timestamp, text) for human-typed prompts in the last `days` days."""
    cutoff = time.time() - days * 86400
    cutoff_iso = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(cutoff))
    files = [f for f in glob.glob(os.path.join(projects, "*", "*.jsonl")) if os.path.getmtime(f) >= cutoff]
    seen_uuid = set()  # forked and resumed sessions copy earlier lines under a new sessionId
    for line in human_lines(files):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        ts = d.get("timestamp") or ""
        uid = d.get("uuid")
        if d.get("type") != "user" or d.get("turnOrigin") != "human" or ts < cutoff_iso or (uid and uid in seen_uuid):
            continue
        seen_uuid.add(uid)
        c = (d.get("message") or {}).get("content")
        text = c if isinstance(c, str) else " ".join(
            x.get("text", "") for x in (c or []) if isinstance(x, dict) and x.get("type") == "text")
        yield d.get("sessionId", "?"), ts, text


def cluster(items, threshold=0.42, min_sessions=2):
    """items: (session, timestamp, raw text). Groups that span >= min_sessions sessions and >= 2 local days."""
    rows, seen = [], set()
    for sess, ts, raw in items:
        n = normalize(raw)
        if len(n) < 12 or SKIP.match(n) or (sess, n) in seen or looks_unsafe(raw):
            continue
        seen.add((sess, n))
        rows.append((sess, ts, n, grams(n[:400])))  # only normalized text is kept, so pastes never reach output
    df = collections.Counter(g for r in rows for g in r[3])
    common = {g for g, c in df.items() if c > max(20, len(rows) * 0.05)}  # stop-trigrams
    index = collections.defaultdict(list)
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, r in enumerate(rows):
        cand = collections.Counter(j for g in r[3] - common for j in index[g])
        for j, shared in cand.items():
            if shared >= 4 and len(r[3] & rows[j][3]) / len(r[3] | rows[j][3]) >= threshold:
                parent[find(i)] = find(j)
        for g in r[3] - common:
            index[g].append(i)
    groups = collections.defaultdict(list)
    for i in range(len(rows)):
        groups[find(i)].append(rows[i])
    out = []
    for g in groups.values():
        sessions = {r[0] for r in g}
        # a real repeat comes back on another day; one message fanned out to several sessions does not
        if len(sessions) >= min_sessions and len({local_day(r[1]) for r in g}) >= 2:
            samples = list(dict.fromkeys(r[2][:100] for r in sorted(g, key=lambda r: r[1])))[:2]
            out.append({"sessions": len(sessions), "prompts": len(g),
                        "first": min(r[1] for r in g)[:16], "last": max(r[1] for r in g)[:16], "samples": samples})
    return sorted(out, key=lambda c: (-c["sessions"], -c["prompts"]))


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252 or cp949
    ap = argparse.ArgumentParser(description="Find requests typed in more than one session: skill candidates.")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--min-sessions", type=int, default=2)
    ap.add_argument("--threshold", type=float, default=0.42)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--projects", default=PROJECTS, help="transcript root (default ~/.claude/projects)")
    a = ap.parse_args(argv)
    items = list(prompts(a.days, a.projects))
    res = cluster(items, a.threshold, a.min_sessions)[:a.top]
    if a.json:
        json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
        return 0
    print(f"# {len(items)} typed prompts in the last {a.days} days; {len(res)} repeated requests")
    for k, c in enumerate(res, 1):
        print(f"\n## {k}. {c['sessions']} sessions, {c['prompts']} prompts, {c['first']} .. {c['last']}")
        for s in c["samples"]:
            print(f"   - {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
