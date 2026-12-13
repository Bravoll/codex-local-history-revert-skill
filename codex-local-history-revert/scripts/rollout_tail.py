"""Read-only Codex tail preflight and isolated copy rehearsal. Never replace live history."""

import argparse
import hashlib
import importlib.util
import json
import os
import socket
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location("rollout_guard", Path(__file__).with_name("revert_guard.py"))
_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_guard)
path, require, uuid_text = _guard.path, _guard.require, _guard.uuid_text

MAX_BYTES = 512 * 1024 * 1024
MAX_LINE = 16 * 1024 * 1024
START = "task_started"
ENDS = {"task_complete", "turn_aborted"}
TAIL_RECORDS = {"turn_context", "event_msg", "response_item"}
TAIL_EVENTS = {
    "task_started", "task_complete", "turn_aborted", "user_message",
    "agent_message", "agent_reasoning", "token_count", "error", "item_completed",
}
TAIL_ITEMS = {"message", "function_call", "function_call_output", "reasoning"}


def scan(log, thread, target, keep, full=None, prefix=None):
    """Compute a candidate from a complete retained/removed turn pair, never from tail length."""
    require(target != keep, "Target and retained turn must differ.")
    whole, retained = hashlib.sha256(), hashlib.sha256()
    state = "retained_history"
    rows = []
    total = keep_bytes = keep_line = marker_line = 0
    end = None
    initial = log.stat()
    require(0 < initial.st_size <= MAX_BYTES, "Rollout size out of supported range.")
    with log.open("rb") as handle:
        line_no = 0
        while raw := handle.readline(MAX_LINE + 1):
            line_no += 1
            total += len(raw)
            require(total <= MAX_BYTES and len(raw) <= MAX_LINE and raw.endswith(b"\n"),
                    f"Line {line_no} is oversized or incomplete.")
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
            require(isinstance(obj, dict) and isinstance(obj.get("payload"), dict),
                    f"Unsupported record at line {line_no}.")
            family, payload = obj.get("type"), obj["payload"]
            event = payload.get("type")
            turn = payload.get("turn_id")
            require(isinstance(family, str) and all(v is None or isinstance(v, str) for v in (event, turn)),
                    f"Unsupported record types at line {line_no}.")
            if line_no == 1:
                require(family == "session_meta" and payload.get("id") == thread,
                        "First session_meta does not match the verified thread ID.")
            else:
                require(family != "session_meta", f"Unexpected session_meta at line {line_no}.")
            whole.update(raw)
            if full is not None:
                full.write(raw)
            if state == "retained_history":
                require(turn != target, f"Target appears before the proven boundary at line {line_no}.")
                retained.update(raw)
                if prefix is not None:
                    prefix.write(raw)
                if family == "event_msg" and event in ENDS and turn == keep:
                    keep_bytes, keep_line = total, line_no
                    state = "prelude"
                continue
            require(len(rows) < 1024, "Tail contains more than 1024 records; inspect manually.")
            require(family in TAIL_RECORDS and turn in (None, target), f"Foreign or unknown record at line {line_no}.")
            if family == "event_msg":
                require(event in TAIL_EVENTS, f"Unreviewed event kind at line {line_no}.")
            if family == "response_item":
                require(event in TAIL_ITEMS, f"Unreviewed response item at line {line_no}.")
            if state == "prelude":
                if family == "event_msg" and event == START and turn == target:
                    marker_line = line_no
                    state = "target"
                else:
                    require(family == "turn_context" and turn == target,
                            f"Cannot assign line {line_no} before the target's start marker.")
            elif state == "target":
                require(not (family == "event_msg" and event == START), f"Another turn starts at line {line_no}.")
                if family == "event_msg" and event in ENDS:
                    require(turn == target, f"Terminal marker is not tied to target at line {line_no}.")
                    end = event
                    state = "after_target"
            else:
                require(family == "event_msg" and event == "token_count" and turn == target,
                        f"Record after terminal marker cannot be assigned to the target at line {line_no}.")
            rows.append({"line": line_no, "family": family,
                         "kind": event if family != "turn_context" else "turn_context"})
    current = log.stat()
    require((initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns)
            == (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
            and total == initial.st_size, "Rollout changed while scanning.")
    require(state == "after_target", "Need the retained terminal marker, target start and target terminal marker.")
    return {"thread": thread, "target_turn": target, "last_retained_turn": keep,
            "source_bytes": total, "source_lines": line_no, "source_sha256": whole.hexdigest(),
            "keep_bytes": keep_bytes, "keep_lines": keep_line, "prefix_sha256": retained.hexdigest(),
            "first_removed_line": keep_line + 1, "last_removed_line": line_no,
            "removed_lines": len(rows), "target_start_line": marker_line,
            "terminal_event": end, "tail_records": rows}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key; do not infer a boundary.")
        result[key] = value
    return result


STAGE_MARKER = "source-stage.json"
STAGE_OWNER = "codex-local-history-revert/source-v1"


def stage_digest(boundary):
    return hashlib.sha256(json.dumps(boundary, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_stage(work):
    marker = _guard.readj(path(work / STAGE_MARKER))
    boundary = _guard.readj(path(work / "boundary.json"))
    require(marker == {"owner": STAGE_OWNER, "work": str(work), "source": marker.get("source"),
                       "host": socket.gethostname().casefold(), "digest": stage_digest(boundary)},
            "No valid local source-stage ownership receipt.")
    log = path(marker["source"], exists=False)
    require(log.suffix.lower() == ".jsonl" and not log.is_relative_to(work)
            and not work.is_relative_to(log.parent), "Source staging and live paths overlap.")
    return log, boundary


def stage(log, destination, thread, target, keep, approved_sha256, approved_keep_bytes, approved_prefix_sha256):
    """Write only new rehearsal artifacts, in a separate directory outside the live store."""
    expected = (approved_sha256, approved_keep_bytes, approved_prefix_sha256)
    first = scan(log, thread, target, keep)
    require((first["source_sha256"], first["keep_bytes"], first["prefix_sha256"]) == expected,
            "Reviewed source hash, cut offset or prefix fingerprint no longer matches.")
    require(not destination.exists(), "Rehearsal directory already exists; never overwrite it.")
    require(log.parent != destination.parent and log.parent not in destination.parents
            and destination not in log.parents, "Rehearsal directory must be separate from the source.")
    require(destination.parent.is_dir(), "Use an existing, verified maintenance parent.")
    destination.mkdir()
    full_path, prefix_path = destination / "original.jsonl", destination / "rehearsal-prefix.jsonl"
    with full_path.open("xb") as full, prefix_path.open("xb") as prefix:
        final = scan(log, thread, target, keep, full, prefix)
        for artifact in (full, prefix):
            artifact.flush()
            os.fsync(artifact.fileno())
    require(final == first and file_sha(full_path) == expected[0] and file_sha(prefix_path) == expected[2],
            "Source or output changed; do not use rehearsal copies.")
    with (destination / "boundary.json").open("x", encoding="utf-8") as receipt:
        json.dump(final, receipt, indent=2)
        receipt.flush()
        os.fsync(receipt.fileno())
    _guard.writej(destination / STAGE_MARKER, {"owner": STAGE_OWNER, "work": str(destination),
                  "source": str(log), "host": socket.gethostname().casefold(), "digest": stage_digest(final)})
    return final


def file_sha(filename):
    with filename.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "stage"):
        command = commands.add_parser(name)
        command.add_argument("--jsonl", required=True)
        command.add_argument("--thread", required=True, type=uuid_text)
        command.add_argument("--turn", required=True, type=uuid_text)
        command.add_argument("--keep", required=True, type=uuid_text)
        if name == "stage":
            command.add_argument("--out", required=True)
            command.add_argument("--source-sha256", required=True)
            command.add_argument("--keep-bytes", required=True, type=int)
            command.add_argument("--prefix-sha256", required=True)
    args = parser.parse_args()
    try:
        log = path(args.jsonl)
        require(log.is_file() and log.suffix.lower() == ".jsonl", "Expected one verified rollout JSONL.")
        if args.command == "inspect":
            result = scan(log, args.thread, args.turn, args.keep)
        else:
            out = path(args.out, exists=False)
            result = stage(log, out, args.thread, args.turn, args.keep, args.source_sha256,
                           args.keep_bytes, args.prefix_sha256)
    except json.JSONDecodeError:
        print("Blocked: invalid JSON record. No live files were changed.", file=sys.stderr)
        return 1
    except (ValueError, OSError, RuntimeError, RecursionError) as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
