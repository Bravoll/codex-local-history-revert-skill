"""Synthetic byte-level tests; no Codex paths are discovered."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

script = Path(__file__).resolve().with_name("rollout_tail.py")
spec = importlib.util.spec_from_file_location("tail", script)
tail = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tail)


def record(family, kind, turn=None, **values):
    if turn:
        values["turn_id"] = turn
    return (json.dumps({"type": family, "payload": {"type": kind, **values}},
                       ensure_ascii=False) + "\r\n").encode()


class RolloutTailTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="synthetic-rollout-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        live = self.root / "source"
        live.mkdir()
        self.log = live / "rollout.jsonl"
        self.thread, self.keep, self.target = (str(uuid4()) for _ in range(3))
        self.prefix = (record("session_meta", "metadata", id=self.thread)
                       + record("event_msg", "user_message", self.keep,
                                message="KEEP \u4fdd\u7559") * 5976
                       + record("event_msg", "task_complete", self.keep))
        self.removed = b"".join([
            record("turn_context", "context", self.target),
            record("event_msg", "task_started", self.target),
            record("event_msg", "user_message", message="UNWANTED_SENTINEL"),
            record("response_item", "message", role="user"),
            record("response_item", "function_call"),
            record("response_item", "function_call_output"),
            record("event_msg", "error"),
            record("event_msg", "token_count"),
            record("event_msg", "turn_aborted", self.target),
        ])
        self.original = self.prefix + self.removed
        self.log.write_bytes(self.original)

    def scan(self):
        return tail.scan(self.log, self.thread, self.target, self.keep)

    def stage(self, report, out):
        return tail.stage(self.log, out, self.thread, self.target, self.keep,
                          report["source_sha256"], report["keep_bytes"], report["prefix_sha256"])

    def test_full_nine_records_not_just_last_two_and_no_text_leak(self):
        result = self.scan()
        self.assertEqual((result["keep_lines"], result["first_removed_line"],
                          result["last_removed_line"], result["removed_lines"]), (5978, 5979, 5987, 9))
        self.assertEqual(result["keep_bytes"], len(self.prefix))
        self.assertNotIn("UNWANTED_SENTINEL", json.dumps(result))
        self.assertEqual(self.log.read_bytes(), self.original)

    def test_stage_crlf_utf8_and_original_are_byte_identical(self):
        out = self.root / "rehearsal"
        result = self.stage(self.scan(), out)
        self.assertEqual((out / "original.jsonl").read_bytes(), self.original)
        self.assertEqual((out / "rehearsal-prefix.jsonl").read_bytes(), self.prefix)
        self.assertEqual(result["prefix_sha256"], hashlib.sha256(self.prefix).hexdigest())
        self.assertEqual(self.log.read_bytes(), self.original)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            self.stage(result, out)

    def test_same_size_drift_blocks_stage_before_copy(self):
        approved = self.scan()
        self.log.write_bytes(self.original.replace(b"UNWANTED", b"REPLACED"))
        out = self.root / "rehearsal"
        with self.assertRaisesRegex(RuntimeError, "no longer matches"):
            self.stage(approved, out)
        self.assertFalse(out.exists())

    def test_later_valid_turn_blocks(self):
        self.log.write_bytes(self.original + record("event_msg", "task_started", str(uuid4())))
        with self.assertRaises(RuntimeError):
            self.scan()

    def test_ambiguous_prelude_blocks(self):
        self.log.write_bytes(self.prefix + record("response_item", "message", role="user") + self.removed)
        with self.assertRaisesRegex(RuntimeError, "before the target"):
            self.scan()

    def test_partial_terminal_record_blocks(self):
        self.log.write_bytes(self.original[:-1])
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            self.scan()

    def test_wrong_thread_and_source_directory_refused(self):
        with self.assertRaisesRegex(RuntimeError, "thread ID"):
            tail.scan(self.log, str(uuid4()), self.target, self.keep)
        with self.assertRaisesRegex(RuntimeError, "separate"):
            self.stage(self.scan(), self.log.parent / "rehearsal")

    def test_cli_isolated_mode(self):
        result = subprocess.run([sys.executable, "-I", "-B", str(script), "inspect",
                                 "--jsonl", str(self.log), "--thread", self.thread, "--turn",
                                 self.target, "--keep", self.keep], check=True, capture_output=True)
        self.assertEqual(json.loads(result.stdout)["removed_lines"], 9)


if __name__ == "__main__":
    unittest.main()
