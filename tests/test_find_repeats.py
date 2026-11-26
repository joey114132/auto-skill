"""Tests for skills/auto-skill/find_repeats.py. Run: python tests/test_find_repeats.py (stdlib only)."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "auto-skill"))
import find_repeats as fr  # noqa: E402

KEY = "sk-ant-" + "a" * 40


class ClusterTests(unittest.TestCase):
    def test_repeat_across_sessions_and_days_is_found(self):
        items = [
            ("s1", "2026-11-01T10:00", "write the weekly status note from this week's commits"),
            ("s2", "2026-11-08T10:00", "write this week's status note from the commits"),
            ("s3", "2026-11-15T10:00", '<pasted_content id="9">long paste</pasted_content> write the weekly status note from commits'),
            ("s3", "2026-11-15T10:05", "write the weekly status note from commits"),  # same session, same text: once
            ("s4", "2026-11-02T11:00", "what is the weather like in Seoul"),
        ]
        got = fr.cluster(items)
        self.assertEqual(len(got), 1, got)
        self.assertEqual(got[0]["sessions"], 3)
        self.assertNotIn("long paste", " ".join(got[0]["samples"]))

    def test_same_message_fanned_out_in_one_minute_is_not_a_repeat(self):
        items = [("a", "2026-11-05T09:00", "ask the other laptop to split the render work"),
                 ("b", "2026-11-05T09:00", "ask the other laptop to split the render work")]
        self.assertEqual(fr.cluster(items), [])

    def test_secrets_and_untagged_pastes_never_reach_output(self):
        items = [("k1", "2026-11-06T01:00", f"set the api key {KEY} in the config please"),
                 ("k2", "2026-11-09T01:00", f"set the api key {KEY} in the config please"),
                 ("p1", "2026-11-06T02:00", "what is the scope of today's check? " * 12),
                 ("p2", "2026-11-09T02:00", "what is the scope of today's check? " * 12),
                 ("m1", "2026-11-06T03:00", "line one\nline two\nline three\nline four"),
                 ("m2", "2026-11-09T03:00", "line one\nline two\nline three\nline four")]
        self.assertEqual(fr.cluster(items), [])

    def test_keyword_secrets_are_dropped(self):
        for text in ("the password is hunter2 for the staging box", "use Bearer abc123def456 on the api call",
                     "set token=abcd1234 in the env file", "my aws secret is wJalrXUtnFEMI/K7MDENG/bPxRfiCY in prod"):
            self.assertTrue(fr.looks_unsafe(text), text)
        self.assertFalse(fr.looks_unsafe("refresh the token usage chart for the report"))
        self.assertFalse(fr.looks_unsafe("summarize /home/me/Downloads/meetup-notes/final_version_2026.pdf please"))

    def test_chatter_is_skipped(self):
        items = [("a", "2026-11-01T01:00", "ok"), ("b", "2026-11-03T01:00", "ok")]
        self.assertEqual(fr.cluster(items), [])

    def test_normalize_strips_urls_and_paths(self):
        self.assertEqual(fr.normalize("see /home/me/a/b.py and https://x.io/y"), "see and")

    def test_local_day_reads_utc(self):
        self.assertEqual(fr.local_day("not a time"), "not a time"[:10])
        self.assertRegex(fr.local_day("2026-11-10T23:59:00.000Z"), r"^2026-11-1[01]$")


class TranscriptTests(unittest.TestCase):
    def test_reads_only_human_lines_and_dedupes_forks(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        old = "2020-01-01T00:00:00.000Z"
        def line(sess, uid, text, origin="human", ts=now):
            return json.dumps({"type": "user", "turnOrigin": origin, "sessionId": sess, "uuid": uid,
                               "timestamp": ts, "message": {"content": text}}, separators=(",", ":"))
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "proj"))
            with open(os.path.join(root, "proj", "s1.jsonl"), "w", encoding="utf-8") as f:
                f.write("\n".join([line("s1", "u1", "typed by a person"),
                                   line("s1", "u2", "sent by a scheduler", origin="cron"),
                                   line("s1", "u3", "too old to count", ts=old),
                                   json.dumps({"type": "user", "turnOrigin": "human", "message": None,
                                               "timestamp": now, "uuid": "u4"}, separators=(",", ":"))]))
            with open(os.path.join(root, "proj", "s2.jsonl"), "w", encoding="utf-8") as f:  # a fork copies u1
                f.write(line("s2", "u1", "typed by a person"))
            got = list(fr.prompts(14, root))
            which = fr.shutil.which
            fr.shutil.which = lambda _: None  # no grep, as on Windows: the Python reader must agree
            try:
                plain = list(fr.prompts(14, root))
            finally:
                fr.shutil.which = which
        self.assertEqual([t for _, _, t in got if t], ["typed by a person"])
        self.assertEqual(got, plain)

    def test_non_ascii_prompts_survive_grep_and_plain_reader(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        text = "주간 보고 노트 써줘 write the weekly status note"
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "proj"))
            with open(os.path.join(root, "proj", "s1.jsonl"), "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"type": "user", "turnOrigin": "human", "sessionId": "s1", "uuid": "k1",
                                    "timestamp": now, "message": {"content": text}}, ensure_ascii=False,
                                   separators=(",", ":")) + "\n" + "\xff\n")  # a stray byte must not make grep say "binary"
            self.assertEqual([t for _, _, t in fr.prompts(14, root)], [text])
            which = fr.shutil.which
            fr.shutil.which = lambda _: None
            try:
                self.assertEqual([t for _, _, t in fr.prompts(14, root)], [text])
            finally:
                fr.shutil.which = which

    def test_lines_without_uuid_are_all_kept(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "proj"))
            with open(os.path.join(root, "proj", "s.jsonl"), "w", encoding="utf-8") as f:
                for t in ("first typed request here", "second typed request here"):
                    f.write(json.dumps({"type": "user", "turnOrigin": "human", "sessionId": "s", "timestamp": now,
                                        "message": {"content": t}}, separators=(",", ":")) + "\n")
            self.assertEqual(len(list(fr.prompts(14, root))), 2)

    def test_main_prints_a_header(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()) as out:
            fr.main(["--projects", root])
        self.assertIn("repeated requests", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
