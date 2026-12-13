"""Guarded repair of one stale tail projection. Never writes the source JSONL."""
import argparse, contextlib, datetime, hashlib, json, os, pathlib, shutil
import socket, sqlite3, subprocess, sys, tempfile, uuid

P = pathlib.Path
TABLES = {
    "thread_items": "thread_id,turn_id,item_id",
    "thread_turns": "thread_id,turn_id",
    "thread_history_projection_state": "thread_id",
    "thread_realtime_items": "thread_id,item_id",
}
EXPECTED_COLS = {
    "thread_items": "thread_id turn_id item_id rollout_ordinal created_at_ms item_json item_type updated_at_ordinal started_at_ms completed_at_ms",
    "thread_turns": "thread_id turn_id rollout_ordinal status error_json started_at completed_at duration_ms first_user_item_id final_agent_item_id rollout_byte_offset rollout_end_ordinal rollout_end_byte_offset root_turn_id client_turn_id",
    "thread_history_projection_state": "thread_id next_rollout_byte_offset next_rollout_ordinal",
    "thread_realtime_items": "thread_id item_id rollout_ordinal created_at_ms item_type item_json",
}
PHASE = "state.json"
PLAN = "plan.json"
AUDIT = "audit.jsonl"
BACKUP = "checkpoint-before-apply.sqlite"


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def uuid_text(value):
    return str(uuid.UUID(value))


def path(value, exists=True):
    p = P(os.path.abspath(value))
    require(p.is_absolute(), "An absolute path is required.")
    for q in [p, *p.parents]:
        if q.exists() or q.is_symlink():
            st = q.lstat()
            require(not q.is_symlink() and not (getattr(st, "st_file_attributes", 0) & 0x400),
                    "Refusing a symlink/reparse point: " + str(q))
    return p.resolve(strict=exists)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def readj(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def writej(p, obj):
    tmp = p.parent / ("tmp-" + uuid.uuid4().hex)
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def audit(work, event, **data):
    with (work / AUDIT).open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(utc=stamp(), event=event, **data), ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def state(work):
    p = work / PHASE
    return readj(p) if p.exists() else {"phase": "ready"}


def set_state(work, phase, plan_id):
    value = dict(phase=phase, plan_id=plan_id, utc=stamp())
    writej(work / PHASE, value)
    audit(work, "state", phase=phase, plan_id=plan_id)


@contextlib.contextmanager
def connect(p, mode="ro"):
    db = sqlite3.connect(p.as_uri() + "?mode=" + mode, uri=True, timeout=1, isolation_level=None)
    try:
        yield db
    finally:
        db.close()


def check(db):
    require(db.execute("pragma quick_check").fetchall() == [("ok",)], "SQLite integrity check failed.")


def shape(db):
    for table, expected in EXPECTED_COLS.items():
        cols = [r[1] for r in db.execute("pragma table_info(" + table + ")")]
        require(cols == expected.split(), "Unknown schema: " + table)
    triggers = db.execute("select name from sqlite_schema where type='trigger'").fetchall()
    require({r[0] for r in triggers} <= {"thread_realtime_items_projection_cleanup"}, "Unknown triggers.")


def projection(db, thread):
    return db.execute("select next_rollout_byte_offset,next_rollout_ordinal from thread_history_projection_state where thread_id=?", (thread,)).fetchone()


def turns(db, thread):
    return db.execute("select turn_id,rollout_byte_offset,rollout_end_byte_offset,rollout_ordinal,status from thread_turns where thread_id=? order by rollout_ordinal desc", (thread,)).fetchall()


def signature(db, plan=None):
    h = hashlib.sha256()
    for table, order in TABLES.items():
        pred, vals = "", ()
        if plan and table in ("thread_items", "thread_turns"):
            pred, vals = " where thread_id is not ? or turn_id is not ?", (plan["thread"], plan["turn"])
        if plan and table == "thread_history_projection_state":
            pred, vals = " where thread_id is not ?", (plan["thread"],)
        for row in db.execute("select * from " + table + pred + " order by " + order, vals):
            h.update(repr((table, row)).encode("utf-8"))
            h.update(b"\n")
    return h.hexdigest()


def scan(log, thread, target=None):
    count, length, seen, last = 0, 0, False, None
    h = hashlib.sha256()
    require(log.stat().st_size <= 512 * 1024 * 1024, "Log exceeds the reviewed 512 MiB limit.")
    with log.open("rb") as f:
        for line in f:
            if not count:
                meta = json.loads(line)
                require(meta.get("type") == "session_meta" and meta.get("payload", {}).get("id") == thread,
                        "JSONL session metadata does not match the requested thread.")
            count += 1
            length += len(line)
            h.update(line)
            last = line
            if target and target.encode() in line:
                seen = True
    require(last and last.endswith(b"\n"), "JSONL does not end at a full line.")
    json.loads(last)
    return dict(bytes=length, lines=count, sha256=h.hexdigest(), target_present=seen)


def stable_copy(db, log, dst):
    files = [db, log]
    wal = P(str(db) + "-wal")
    if wal.is_file():
        files.append(path(wal))
    old = {f: digest(f) for f in files}
    names = {db: "thread_history_1.sqlite", log: "rollout.jsonl", wal: "thread_history_1.sqlite-wal"}
    for f in files:
        shutil.copyfile(f, dst / names[f])
    require(wal.exists() == (wal in files) and old == {f: digest(f) for f in files}, "Source changed while copying; no checkpoint accepted.")
    require(all(digest(dst / names[f]) == old[f] for f in files), "Copied bytes do not match source.")
    # Consolidate only the copy, including committed WAL; do not open the live SQLite.
    local = dst / names[db]
    with connect(local, "rw") as c:
        check(c)
        shape(c)
        result = c.execute("pragma wal_checkpoint(TRUNCATE)").fetchone()
        require(not result or result[0] == 0, "Could not consolidate snapshot WAL.")
        require(c.execute("pragma journal_mode=DELETE").fetchone()[0].lower() == "delete", "Could not seal snapshot.")
    return local, dst / names[log]


def scopes(db, log, work):
    require(db.name == "thread_history_1.sqlite" and log.suffix.lower() == ".jsonl", "Require explicit history SQLite and rollout JSONL.")
    require(work not in [db, *db.parents, log, *log.parents] and db.parent not in [work, *work.parents]
            and log.parent not in [work, *work.parents], "Work directory and live roots must be separate.")


def inspect(db, log, thread, work):
    scopes(db, log, work)
    with tempfile.TemporaryDirectory(prefix="inspect-", dir=work) as t:
        sdb, sl = stable_copy(db, log, P(t))
        with connect(sdb) as c:
            tr = turns(c, thread)
            p = projection(c, thread)
        return dict(thread=thread, log=scan(sl, thread), projection=p,
                    recent_turns=[dict(id=r[0], start=r[1], end=r[2], ordinal=r[3], status=r[4]) for r in tr[:5]],
                    assessment="projection-beyond-EOF" if p and p[0] > sl.stat().st_size else "no-stale-EOF-proven")


def snapshot(db, log, thread, work):
    scopes(db, log, work)
    dest = work / "snapshot"
    require(not dest.exists(), "Snapshot exists; use another case directory.")
    dest.mkdir()
    sdb, sl = stable_copy(db, log, dest)
    marker = dict(thread=thread, db=str(db), jsonl=str(log), history_sha256=digest(sdb), log=scan(sl, thread))
    writej(dest / "manifest.json", marker)
    audit(work, "snapshot_verified")
    return marker


def vetted_snapshot(work):
    d = work / "snapshot"
    m = readj(d / "manifest.json")
    sdb, sl = d / "thread_history_1.sqlite", d / "rollout.jsonl"
    require(digest(sdb) == m["history_sha256"] and scan(sl, m["thread"]) == m["log"], "Snapshot no longer matches its manifest.")
    return m, sdb, sl


def target_rows(db, p):
    return [db.execute("select * from " + t + " where thread_id=? and turn_id=?", (p["thread"], p["turn"])).fetchall() for t in ("thread_turns", "thread_items")]


def validate_before(db, p):
    ts = turns(db, p["thread"])
    require([v[0] for v in ts[:2]] == [p["turn"], p["keep"]], "Target is not the last turn followed by the exact retain turn.")
    n = p["log"]["bytes"]
    require(projection(db, p["thread"]) == tuple(p["old"]), "Old cursor differs.")
    require(ts[0][1] is not None and n <= ts[0][1] < ts[0][2] == p["old"][0] and ts[1][2] is not None and ts[1][2] <= n,
            "Recorded turn boundaries do not bracket the clean prefix.")
    counts = target_rows(db, p)
    require(all(len(a) == 1 for a in counts), "Adapter expects one turn row and one tool-output item only.")
    require(counts[1][0][6] in {"functionCallOutput", "function_call_output"}, "Not the tested kind of tool-output turn.")


def validate_after(db, p):
    ts = turns(db, p["thread"])
    require(ts and ts[0][0] == p["keep"] and all(r[0] != p["turn"] for r in ts)
            and not any(target_rows(db, p)) and projection(db, p["thread"]) == tuple(p["new"]),
            "Postcondition failed: target absent, retained turn last, cursor aligned.")


def apply_delta(db, p):
    validate_before(db, p)
    untouched = signature(db, p)
    for table in ("thread_items", "thread_turns"):
        require(db.execute("delete from " + table + " where thread_id=? and turn_id=?", (p["thread"], p["turn"])).rowcount == 1, "Target changed.")
    require(db.execute("update thread_history_projection_state set next_rollout_byte_offset=?,next_rollout_ordinal=? where thread_id=? and next_rollout_byte_offset=? and next_rollout_ordinal=?", (*p["new"], p["thread"], *p["old"])).rowcount == 1, "Cursor changed.")
    validate_after(db, p)
    require(signature(db, p) == untouched, "Unrelated history changed.")
    check(db)


def make_plan(work, db, log, thread, turn, keep, nbytes, lines):
    require(not (work / PLAN).exists() and not (work / PHASE).exists(), "Plan/state already exists; create a fresh case.")
    m, sdb, sl = vetted_snapshot(work)
    require((m["thread"], m["db"], m["jsonl"]) == (thread, str(db), str(log)), "Snapshot target differs.")
    facts = scan(sl, thread, turn)
    require((facts["bytes"], facts["lines"]) == (nbytes, lines) and not facts["target_present"],
            "Explicitly verified retained prefix does not match; this script does not truncate JSONL.")
    with connect(sdb) as src:
        old = projection(src, thread)
        require(old and old[0] > nbytes and old[1] > lines, "Not the supported stale-tail condition.")
        before = signature(src)
    p = dict(version=1, id=uuid.uuid4().hex, host=socket.gethostname().casefold(), thread=thread, turn=turn, keep=keep,
             db=str(db), jsonl=str(log), log=facts, old=list(old), new=[nbytes, lines], before=before)
    tmp = work / "rehearsal.sqlite"
    require(not tmp.exists(), "Rehearsal already exists.")
    shutil.copyfile(sdb, tmp)
    with connect(tmp, "rw") as c:
        shape(c)
        c.execute("begin immediate")
        apply_delta(c, p)
        p["after"] = signature(c)
        c.commit()
    writej(work / PLAN, p)
    set_state(work, "ready", p["id"])
    audit(work, "offline_rehearsal_pass", plan_id=p["id"])
    return p


def windows_guard(db, log, thread):
    require(os.name == "nt", "Live adapter is Windows-only.")
    state_db = path(db.parent / "state_5.sqlite")
    with connect(state_db) as mapping:
        row = mapping.execute("select rollout_path,history_mode from threads where id=?", (thread,)).fetchone()
        require(row and row[1] == "paginated" and os.path.samefile(row[0], log),
                "Local state index does not map this paginated thread to the supplied log.")
    import ctypes
    from ctypes import wintypes
    system = P(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    output = subprocess.check_output([str(system / "tasklist.exe"), "/FO", "CSV", "/NH"], timeout=15)
    import csv
    names = [row[0].lower() for row in csv.reader(output.decode("mbcs", errors="replace").splitlines()) if row]
    require(not any(v.startswith(("codex", "chatgpt")) for v in names), "Exit Codex/ChatGPT and helper processes normally before writing.")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    held = []
    try:
        for f in (db, P(str(db)+"-wal"), P(str(db)+"-shm"), log):
            if f.exists():
                safe = path(f)
                h = k.CreateFileW(str(safe), 0x80000000, 0, None, 3, 0, None)
                require(h != ctypes.c_void_p(-1).value and h is not None, "A file is busy or inaccessible: " + str(f))
                held.append(h)
    finally:
        for h in held:
            k.CloseHandle(h)


@contextlib.contextmanager
def case_lock(work):
    f = work / "operation.lock"
    try:
        fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError("A writer marker remains. Do not delete it until the prior process is verified stopped and state is reconciled.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(str(os.getpid()) + "\n")
        yield
    finally:
        f.unlink()


def backup_from(db, dest):
    require(not dest.exists(), "Pre-apply checkpoint already exists; never overwrite an existing recovery point.")
    with connect(db) as src, contextlib.closing(sqlite3.connect(str(dest), timeout=1)) as out:
        src.backup(out)
        check(out)


def mutate(work, action, token, lab=False):
    p = readj(work / PLAN)
    db, log = path(p["db"]), path(p["jsonl"])
    scopes(db, log, work)
    require(token == {"apply":"APPLY", "rollback":"ROLLBACK"}[action] + " " + p["turn"], "Wrong exact confirmation.")
    require(p.get("version") == 1 and p.get("host") == socket.gethostname().casefold(), "Plan version or host differs.")
    if not lab:
        windows_guard(db, log, p["thread"])
    with case_lock(work), connect(db, "rw") as c:
        s = state(work)
        require(s["plan_id"] == p["id"], "Plan and durable state disagree.")
        require(s["phase"] == {"apply":"ready", "rollback":"awaiting_visual_check"}[action], "Wrong phase. Do not double-submit.")
        c.execute("pragma foreign_keys=on")
        c.execute("begin immediate")
        require(scan(log, p["thread"], p["turn"]) == p["log"], "Live JSONL changed since the plan.")
        shape(c)
        cp = work / BACKUP
        if action == "apply":
            require(signature(c) == p["before"], "Live history changed since preview. Start a fresh case.")
            backup_from(db, cp)
            with connect(cp) as b:
                require(signature(b) == p["before"], "Pre-apply backup did not match.")
            audit(work, "pre_apply_checkpoint", sha256=digest(cp))
            apply_delta(c, p)
            require(signature(c) == p["after"], "Live result differs from rehearsal.")
            pending, done = "apply_pending", "awaiting_visual_check"
        else:
            require(signature(c) == p["after"], "History changed after apply; cannot roll back automatically.")
            with connect(cp) as b:
                require(signature(b) == p["before"], "Checkpoint differs from known before-state.")
                rr = target_rows(b, p)
            for table, rows in zip(("thread_turns", "thread_items"), rr):
                require(len(rows) == 1, "Checkpoint missing target row.")
                c.execute("insert into " + table + " values(" + ",".join("?" for _ in rows[0]) + ")", rows[0])
            c.execute("update thread_history_projection_state set next_rollout_byte_offset=?,next_rollout_ordinal=? where thread_id=?", (*p["old"], p["thread"]))
            require(signature(c) == p["before"], "Restored state differs from checkpoint.")
            check(c)
            pending, done = "rollback_pending", "rolled_back"
        set_state(work, pending, p["id"])
        c.commit()
        set_state(work, done, p["id"])
    return state(work)


def reconcile(work):
    p = readj(work / PLAN)
    s = state(work)
    require(s["plan_id"] == p["id"] and s["phase"] in {"apply_pending","rollback_pending"}, "No pending transition.")
    require(not (work / "operation.lock").exists(), "A writer marker remains; reconcile only after an operator confirms the process ended.")
    with connect(path(p["db"])) as c:
        h = signature(c)
    if h == p["after"]:
        done = "awaiting_visual_check"
    elif h == p["before"]:
        done = "not_applied" if s["phase"] == "apply_pending" else "rolled_back"
    else:
        raise RuntimeError("Live state matches neither checkpoint. Preserve evidence and do not retry.")
    set_state(work, done, p["id"])
    return state(work)


def finish(work, token):
    p = readj(work / PLAN)
    require(token == "PASS " + p["turn"] and state(work)["phase"] == "awaiting_visual_check", "Wrong phase or confirmation.")
    require(state(work)["plan_id"] == p["id"], "Plan and durable state disagree.")
    with connect(path(p["db"])) as c:
        validate_after(c, p)
        check(c)
    set_state(work, "completed", p["id"])
    return state(work)


def receipt(work, observation):
    p = readj(work / PLAN)
    s = state(work)
    require(s["phase"] in {"completed", "rolled_back", "not_applied"} and s["plan_id"] == p["id"],
            "Do not close out before the final disposition is known.")
    out = work / "agent-handoff.json"
    require(not out.exists(), "Receipt already exists; review it first.")
    al = work / AUDIT
    raw = al.read_bytes()
    records = [json.loads(line) for line in raw.splitlines()]
    require(records and any(x.get("phase") == s["phase"] for x in records), "Audit evidence incomplete.")
    evidence = [dict(utc=x.get("utc"), event=x.get("event"), phase=x.get("phase"))
                for x in records if x.get("event") in {"snapshot_verified","state","wizard_open","pre_apply_checkpoint","offline_rehearsal_pass","blocked"}]
    cp = work / BACKUP
    record = dict(schema=1, created_utc=stamp(), plan_id=p["id"], thread=p["thread"],
                  removed_turn=p["turn"], retained_turn=p["keep"], disposition=s["phase"],
                  observation=observation, original_audit_sha256=hashlib.sha256(raw).hexdigest(),
                  evidence=evidence, checkpoint_sha256=digest(cp) if cp.exists() else None,
                  raw_log_cleanup="not_authorized_by_this_receipt")
    writej(out, record)
    require(readj(out) == record, "Receipt readback failed.")
    return dict(receipt=str(out), evidence_events=len(evidence), disposition=s["phase"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest="command", required=True)
    for name in ("inspect", "snapshot", "plan"):
        sp = subs.add_parser(name)
        for flag in ("db", "jsonl", "thread", "work"):
            sp.add_argument("--"+flag, required=True)
        if name == "plan":
            for flag in ("turn","keep"):
                sp.add_argument("--"+flag, required=True)
            sp.add_argument("--prefix-bytes", type=int, required=True)
            sp.add_argument("--prefix-lines", type=int, required=True)
    for name in ("status","apply","rollback","finish","reconcile","closeout"):
        sp = subs.add_parser(name)
        sp.add_argument("--work", required=True)
        if name in ("apply","rollback","finish"):
            sp.add_argument("--confirm", required=True)
        if name == "closeout":
            sp.add_argument("--observation", required=True, choices=["client-and-db-confirmed","operator-verified-rollback","not-applied"])
    a = ap.parse_args()
    if a.command in ("inspect","snapshot","plan"):
        db, log, thread = path(a.db), path(a.jsonl), uuid_text(a.thread)
        w = path(a.work, False)
        scopes(db, log, w)
        w.mkdir(parents=True, exist_ok=True)
        if a.command == "inspect":
            result = inspect(db, log, thread, w)
        elif a.command == "snapshot":
            result = snapshot(db, log, thread, w)
        else:
            turn, keep = uuid_text(a.turn), uuid_text(a.keep)
            require(len({thread,turn,keep}) == 3 and min(a.prefix_bytes,a.prefix_lines) > 0, "Invalid target or prefix.")
            result = make_plan(w, db, log, thread, turn, keep, a.prefix_bytes, a.prefix_lines)
    else:
        w = path(a.work)
        try:
            if a.command == "status":
                result = state(w)
            elif a.command in ("apply","rollback"):
                result = mutate(w, a.command, a.confirm)
            elif a.command == "finish":
                result = finish(w, a.confirm)
            elif a.command == "closeout":
                require(state(w)["phase"] == {"client-and-db-confirmed":"completed","operator-verified-rollback":"rolled_back","not-applied":"not_applied"}[a.observation],
                        "Observation and state disagree.")
                result = receipt(w, a.observation)
            else:
                result = reconcile(w)
        except (RuntimeError, OSError, sqlite3.Error, ValueError, KeyError) as e:
            if a.command != "status":
                audit(w, "blocked", action=a.command, reason=str(e))
            raise
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, sqlite3.Error, ValueError, KeyError) as e:
        print("STOP: " + str(e), file=sys.stderr)
        sys.exit(1)
