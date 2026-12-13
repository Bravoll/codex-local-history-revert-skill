"""Apply or undo one reviewed Windows Codex rollout tail. Never writes SQLite."""
import argparse
import contextlib
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys

_spec = importlib.util.spec_from_file_location("rollout_tail", Path(__file__).with_name("rollout_tail.py"))
tail = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tail)
guard = tail._guard
path, require = guard.path, guard.require
PLAN = "source-plan.json"
STATE = "source-state.json"


def token(plan, action):
    return action.upper() + " " + plan["id"]


def plan_id(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def win_api():
    require(os.name == "nt", "Live JSONL repair is supported only on Windows.")
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetDriveTypeW.argtypes = [w.LPCWSTR]
    k.GetDriveTypeW.restype = w.UINT
    k.GetVolumeInformationW.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD, w.LPDWORD,
                                       w.LPDWORD, w.LPDWORD, w.LPWSTR, w.DWORD]
    k.GetVolumeInformationW.restype = w.BOOL
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.CloseHandle.restype = w.BOOL
    k.ReplaceFileW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.LPVOID, w.LPVOID]
    k.ReplaceFileW.restype = w.BOOL
    return ctypes, k


def fixed_ntfs(location):
    ctypes, k = win_api()
    root = location.anchor
    require(k.GetDriveTypeW(root) == 3, "Use a fixed local Windows volume.")
    fs = ctypes.create_unicode_buffer(32)
    if not k.GetVolumeInformationW(root, None, 0, None, None, None, fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    require(fs.value.upper() == "NTFS", "Live JSONL replacement requires local NTFS.")


def no_client():
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    data = subprocess.check_output([str(system / "tasklist.exe"), "/FO", "CSV", "/NH"], timeout=15)
    names = [row[0].lower() for row in csv.reader(data.decode("mbcs", errors="replace").splitlines()) if row]
    require(any(name.endswith(".exe") for name in names), "Could not validate the process list.")
    require(not any(name.startswith(("codex", "chatgpt")) for name in names),
            "Exit Codex, ChatGPT and their writers normally. Use a separate local terminal.")


@contextlib.contextmanager
def file_gate(filename, *, share, new=False):
    """Deny write handles while validating the rollout; allow the final rename."""
    ctypes, k = win_api()
    import msvcrt
    access = 0xC0000000 if new else 0x80000000
    h = k.CreateFileW(str(filename), access, share, None, 4 if new else 3, 0x80, None)
    if h in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(h, os.O_BINARY | (os.O_RDWR if new else os.O_RDONLY))
    except BaseException:
        k.CloseHandle(h)
        raise
    with os.fdopen(fd, "r+b" if new else "rb") as file:
        yield file



@contextlib.contextmanager
def named_mutex(location, namespace):
    """Serialize cooperating cases across sessions for this canonical rollout path."""
    ctypes, k = win_api()
    from ctypes import wintypes as w
    k.CreateMutexW.argtypes = [w.LPVOID, w.BOOL, w.LPCWSTR]
    k.CreateMutexW.restype = w.HANDLE
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.WaitForSingleObject.restype = w.DWORD
    k.ReleaseMutex.argtypes = [w.HANDLE]
    k.ReleaseMutex.restype = w.BOOL
    key = hashlib.sha256(os.path.normcase(str(location)).encode("utf-8")).hexdigest()
    handle = k.CreateMutexW(None, False, "Global\\CodexRolloutRevert-" + namespace + "-" + key)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    acquired = False
    try:
        result = k.WaitForSingleObject(handle, 0)
        acquired = result in (0, 0x80)
        require(acquired, "Another operation owns the rollout lock, or the lock could not be acquired.")
        yield
    finally:
        if acquired:
            k.ReleaseMutex(handle)
        k.CloseHandle(handle)


def source_mutex(log):
    return named_mutex(log, "source")


def case_mutex(work):
    return named_mutex(work, "case")


def layout(work, log, db):
    guard.scopes(db, log, work)
    require(work.is_dir() and log.is_file() and log.name.startswith("rollout-"), "Invalid case or rollout path.")
    require(not work.is_relative_to(db.parent) and not work.is_relative_to(log.parent),
            "Use a case directory outside the Codex data roots.")
    fixed_ntfs(log)
    fixed_ntfs(work)


def fingerprint(file):
    h, size, lines = hashlib.sha256(), 0, 0
    file.seek(0)
    while part := file.read(1024 * 1024):
        size += len(part)
        require(size <= tail.MAX_BYTES, "File exceeds reviewed size limit.")
        lines += part.count(b"\n")
        h.update(part)
    return {"bytes": size, "lines": lines, "sha256": h.hexdigest()}


def expected(boundary, variant):
    if variant == "original":
        return {"bytes": boundary["source_bytes"], "lines": boundary["source_lines"],
                "sha256": boundary["source_sha256"]}
    return {"bytes": boundary["keep_bytes"], "lines": boundary["keep_lines"],
            "sha256": boundary["prefix_sha256"]}


def at(filename):
    with path(filename).open("rb") as f:
        return fingerprint(f)


def validate_projection(db, log, boundary):
    """This also fences rollback when the projection was already changed."""
    guard.windows_guard(db, log, boundary["thread"])
    with guard.connect(db) as c:
        guard.shape(c)
        turns = guard.turns(c, boundary["thread"])
        cursor = guard.projection(c, boundary["thread"])
        require([row[0] for row in turns[:2]] == [boundary["target_turn"], boundary["last_retained_turn"]],
                "The projection does not contain the exact original tail; undo the SQLite step first if it was applied.")
        require(cursor and cursor[0] == boundary["source_bytes"] and cursor[1] > boundary["keep_lines"]
                and turns[0][1] is not None and boundary["keep_bytes"] <= turns[0][1] < turns[0][2] == cursor[0]
                and turns[1][2] is not None and turns[1][2] <= boundary["keep_bytes"],
                "Projection cursor and tail bounds do not match the reviewed full rollout.")


def prepare(work, log, db):
    layout(work, log, db)
    with case_mutex(work):
        require(not (work / PLAN).exists() and not (work / STATE).exists(), "Case already prepared.")
        staged_log, boundary = tail.read_stage(work)
        require(staged_log == log, "Source-stage receipt points to another rollout.")
        findings = tail.scan(log, boundary["thread"], boundary["target_turn"], boundary["last_retained_turn"])
        require(findings == boundary, "Live rollout differs from the staged boundary.")
        require(at(work / "original.jsonl") == expected(boundary, "original")
                and at(work / "rehearsal-prefix.jsonl") == expected(boundary, "prefix"), "Rehearsal artifacts changed.")
        validate_projection(db, log, boundary)
        data = {"version": 1, "host": socket.gethostname().casefold(), "work": str(work),
                "source": str(log), "history_db": str(db), "boundary": boundary}
        plan = {**data, "id": plan_id(data)}
        guard.writej(work / PLAN, plan)
        return {"plan": plan["id"], "phase": "ready", "apply": token(plan, "apply"), "rollback": token(plan, "rollback")}


def load_plan(work):
    plan = guard.readj(path(work / PLAN))
    data = {k: v for k, v in plan.items() if k != "id"}
    require(plan["id"] == plan_id(data) and plan["work"] == str(work)
            and plan["host"] == socket.gethostname().casefold(), "Case plan hash, path or host changed.")
    log = path(plan["source"], exists=False)
    db = path(plan["history_db"])
    if (work / STATE).exists():
        state = guard.readj(path(work / STATE))
        require(state["plan"] == plan["id"], "State belongs to a different plan.")
    else:
        state = {"phase": "ready"}
    return plan, state, log, db


def persist(work, plan, phase, **extra):
    value = {"plan": plan["id"], "phase": phase, "utc": guard.stamp(), **extra}
    guard.writej(work / STATE, value)
    return value


def inspect_state(work):
    plan, state, log, _ = load_plan(work)
    current = at(log) if log.exists() else None
    actual = next((variant for variant in ("original", "prefix") if current == expected(plan["boundary"], variant)),
                  "missing" if current is None else "changed")
    siblings = []
    for action in ("apply", "rollback"):
        for artifact in sibling_paths(log, plan, action):
            if artifact.exists():
                siblings.append(str(path(artifact)))
    return {**state, "plan": plan["id"], "live": actual, "live_fingerprint": current, "sibling_artifacts": siblings}


def sibling_paths(log, plan, action):
    base = f".codex-revert-{plan['id'][:20]}-{action}"
    return log.with_name(base + ".staged"), log.with_name(base + ".previous")


def replace(work, action, confirmation):
    with case_mutex(work), contextlib.ExitStack() as held:
        plan, state, log, db = load_plan(work)
        held.enter_context(source_mutex(log))
        require(confirmation == token(plan, action), "Confirmation must match this exact plan and action.")
        need_phase, start, end, artifact, final_phase = (
            ("ready", "original", "prefix", "rehearsal-prefix.jsonl", "applied")
            if action == "apply" else ("applied", "prefix", "original", "rolled_back")
        )
        require(state["phase"] == need_phase, "Wrong phase. Inspect and reconcile pending state before any retry.")
        layout(work, log, db)
        boundary = plan["boundary"]
        validate_projection(db, log, boundary)
        require(at(work / "original.jsonl") == expected(boundary, "original")
                and at(work / "rehearsal-prefix.jsonl") == expected(boundary, "prefix"), "Protected copies changed.")
        staged, previous = sibling_paths(log, plan, action)
        for sibling in (staged, previous):
            require(not path(sibling, exists=False).exists(), "A sibling file already exists; inspect rather than overwrite.")
        ctypes, k = win_api()
        with file_gate(log, share=1 | 4) as current:
            info = os.fstat(current.fileno())
            require(info.st_nlink == 1 and info.st_ino != 0 and os.path.samestat(info, log.stat())
                    and fingerprint(current) == expected(boundary, start), "Live rollout changed, has aliases, or is not provably unique.")
            persist(work, plan, action + "_pending", staged=str(staged), previous=str(previous))
            with path(work / artifact).open("rb") as src, staged.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            require(at(staged) == expected(boundary, end), "Replacement file did not verify.")
            no_client()
            require(path(log) == log and os.path.samestat(info, log.stat()), "Live path changed at the replacement boundary.")
            # No ignore-ACL flags. Always supply a same-volume backup name for Windows' documented partial failures.
            if not k.ReplaceFileW(str(log), str(staged), str(previous), 0, None, None):
                raise ctypes.WinError(ctypes.get_last_error())
        require(at(log) == expected(boundary, end) and at(previous) == expected(boundary, start),
                "Post-write fingerprints disagree. Do not restart Codex; inspect both protected copies.")
        return persist(work, plan, final_phase, live=end, previous=str(previous))


def reconcile(work):
    with case_mutex(work), contextlib.ExitStack() as held:
        plan, state, log, _ = load_plan(work)
        held.enter_context(source_mutex(log))
        no_client()
        action = {"apply_pending": "apply", "rollback_pending": "rollback"}.get(state["phase"])
        require(action, "No pending transition to reconcile.")
        seen = inspect_state(work)
        before, after, phase = ("original", "prefix", "applied") if action == "apply" else ("prefix", "original", "rolled_back")
        _, previous = sibling_paths(log, plan, action)
        if seen["live"] == after:
            require(at(previous) == expected(plan["boundary"], before), "Expected previous copy is unverified.")
            return persist(work, plan, phase, live=after, previous=str(previous))
        if seen["live"] == before and not previous.exists():
            return persist(work, plan, action + "_not_applied", live=before,
                           retained_artifacts=seen["sibling_artifacts"])
        raise RuntimeError("Missing, divergent or partial live state. Keep the client closed and preserve all copies; no automatic retry.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "status", "apply", "rollback", "reconcile"):
        sub = commands.add_parser(name)
        sub.add_argument("--work", required=True)
        if name == "prepare":
            sub.add_argument("--jsonl", required=True)
            sub.add_argument("--history-db", required=True)
        if name in {"apply", "rollback"}:
            sub.add_argument("--confirm", required=True)
    args = parser.parse_args()
    try:
        work = path(args.work)
        if args.command == "prepare":
            result = prepare(work, path(args.jsonl), path(args.history_db))
        elif args.command == "status":
            result = inspect_state(work)
        elif args.command == "reconcile":
            result = reconcile(work)
        else:
            result = replace(work, args.command, args.confirm)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, sqlite3.Error, subprocess.SubprocessError) as err:
        # Calls may have stopped after the Windows replacement. Never say no files changed here.
        print(json.dumps({"status": "blocked_or_pending", "reason": str(err),
                          "next": "Do not replay. Check status and retain all case artifacts."}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
