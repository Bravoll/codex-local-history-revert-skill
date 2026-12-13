"""Phase two: archive, preview and purge owned SQLite and/or JSONL recovery cases."""
import argparse, hashlib, json, locale, os, pathlib, re, socket, stat, sys, uuid
import importlib.util
_script = pathlib.Path(__file__).resolve().with_name("revert_guard.py")
_spec = importlib.util.spec_from_file_location("revert_guard", _script)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

P = pathlib.Path
MARKER = ".codex-revert-case.json"
OWNER = "codex-local-history-revert/v1.1"
WIZARD = "wizard.lock"
CLEAN = "closeout.lock"
FINAL = {"completed", "rolled_back", "not_applied"}
TOP = {MARKER, "plan.json", "state.json", "rehearsal.sqlite", "rehearsal.sqlite-wal",
       "rehearsal.sqlite-shm", "audit.jsonl", "agent-handoff.json",
       "checkpoint-before-apply.sqlite", "checkpoint-before-apply.sqlite-wal",
       "checkpoint-before-apply.sqlite-shm"}
SNAP = {"snapshot/manifest.json", "snapshot/rollout.jsonl", "snapshot/thread_history_1.sqlite",
        "snapshot/thread_history_1.sqlite-wal", "snapshot/thread_history_1.sqlite-shm"}
ALLOWED_EVENTS = {"snapshot_verified", "state", "wizard_open", "wizard_closed",
                  "offline_rehearsal_pass", "pre_apply_checkpoint", "blocked"}


def chinese():
    if os.name == "nt":
        try:
            import ctypes
            return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023 == 4
        except (AttributeError, OSError):
            pass
    return (locale.getlocale()[0] or "").lower().startswith("zh")


def emit(event, zh, en, **data):
    print(json.dumps(dict(event=event, message=zh if chinese() else en, **data),
                     ensure_ascii=False, sort_keys=True), flush=True)


def need(c, why):
    guard.require(c, why)


def sha_obj(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def case_path(raw, must_exist=True):
    p = guard.path(raw, must_exist)
    need(p.name.lower().startswith("codex-revert-") and len(p.name) > len("codex-revert-"), "Case name must start with codex-revert-.")
    need(p.parent != p and p.parent != P(p.anchor), "Case must be below a dedicated maintenance directory.")
    blocked = [P.home(), P.home() / ".codex", P(__file__).resolve().parent.parent]
    for k in ("CODEX_HOME", "CODEX_SQLITE_HOME"):
        if os.environ.get(k):
            blocked.append(P(os.environ[k]))
    for q in map(lambda x:x.resolve(), blocked):
        need(p != q and p not in q.parents, "Case encloses a protected location.")
        if q != P.home().resolve():
            need(q not in p.parents, "Case may not be inside Codex or the skill installation.")
    return p


def init_case(raw):
    p = case_path(raw, False)
    need(not p.exists() and p.parent.is_dir(), "Supply a new case folder and an existing reviewed parent.")
    p.mkdir(mode=0o700)
    marker = dict(owner=OWNER, absolute_path=str(p), host=socket.gethostname().casefold(),
                  case_id=uuid.uuid4().hex, created_utc=guard.stamp())
    guard.writej(p / MARKER, marker)
    return marker


def marker_at(work):
    marker = guard.readj(guard.path(work / MARKER))
    need(marker.get("owner") == OWNER and marker.get("host") == socket.gethostname().casefold()
         and marker.get("absolute_path") == str(work), "Not an owned, locally created managed case.")
    return marker


def no_writer(work, allow_closeout_lock=False):
    for f in (WIZARD, "operation.lock", CLEAN):
        if f == CLEAN and allow_closeout_lock:
            continue
        p = work / f
        need(not p.exists() and not p.is_symlink(), "A first-stage or closeout writer marker is present: " + f)


def safe_asset(p, work):
    st = p.lstat()
    need(not p.is_symlink() and not (getattr(st, "st_file_attributes", 0) & 0x400),
         "Reparse point or symbolic link in case: " + str(p))
    actual = guard.path(p)
    need(work in actual.parents and actual == p, "Entry escaped the case.")
    if stat.S_ISREG(st.st_mode):
        need(st.st_nlink == 1, "Hard-linked file is not eligible: " + str(p))
        return "file"
    need(stat.S_ISDIR(st.st_mode), "Unexpected device or special file: " + str(p))
    return "dir"


def inventory(work, lock=False):
    entries = []
    for p in sorted(work.iterdir()):
        if lock and p.name == CLEAN:
            continue
        kind = safe_asset(p, work)
        if kind == "dir":
            need(p.name == "snapshot", "Unrecognized directory: " + p.name)
            entries.append(dict(path=p.name, kind="dir"))
            for f in sorted(p.iterdir()):
                rel = f.relative_to(work).as_posix()
                need(rel in SNAP and safe_asset(f, work) == "file", "Unrecognized snapshot entry: " + rel)
                entries.append(dict(path=rel, kind="file", bytes=f.stat().st_size, sha256=guard.digest(f)))
        else:
            need(p.name in TOP, "Unrecognized file: " + p.name)
            entries.append(dict(path=p.name, kind="file", bytes=p.stat().st_size, sha256=guard.digest(p)))
    return entries


def capture(work, observation):
    marker = marker_at(work)
    p = guard.readj(guard.path(work / guard.PLAN))
    s = guard.readj(guard.path(work / guard.PHASE))
    need(p.get("host") == marker["host"] and s.get("plan_id") == p.get("id")
         and s.get("phase") in FINAL, "Technical disposition or plan does not match.")
    need(observation == {"completed":"client-and-db-confirmed",
         "rolled_back":"operator-verified-rollback","not_applied":"not-applied"}[s["phase"]], "Missing or inconsistent operator verification.")
    db, log = guard.path(p["db"]), guard.path(p["jsonl"])
    guard.scopes(db, log, work)
    # Read bytes, but export event metadata only. No second-stage receipt file is written.
    raw = guard.path(work / guard.AUDIT).read_bytes()
    audit_sha = hashlib.sha256(raw).hexdigest()
    rows = [json.loads(line) for line in raw.splitlines()]
    phases = [i for i,row in enumerate(rows) if row.get("event") == "state" and row.get("phase") == s["phase"]]
    closed = [i for i,row in enumerate(rows) if row.get("event") == "wizard_closed"]
    need(phases and closed and closed[-1] > phases[-1], "No audited normal first-wizard exit after the final technical transition.")
    events = [dict(utc=row.get("utc"),event=row.get("event"),phase=row.get("phase"),action=row.get("action"))
              for row in rows if row.get("event") in ALLOWED_EVENTS]
    manifest, copydb, copylog = guard.vetted_snapshot(work)
    need((manifest["thread"], manifest["db"], manifest["jsonl"]) == (p["thread"], str(db), str(log)), "Snapshot belongs to a different case.")
    recovery = {"sealed_snapshot_sha256":guard.digest(copydb),"source_prefix_sha256":guard.digest(copylog)}
    if s["phase"] in {"completed","rolled_back"}:
        checkpoint = guard.path(work / guard.BACKUP)
        recovery["pre_apply_checkpoint_sha256"] = guard.digest(checkpoint)
        need(any(row.get("event") == "pre_apply_checkpoint" and row.get("sha256") == recovery["pre_apply_checkpoint_sha256"] for row in rows),
             "Last restore point changed or was not audited.")
    result = dict(case_id=marker["case_id"], case=str(work), plan_id=p["id"], thread=p["thread"],
                  target_turn=p["turn"], retained_turn=p["keep"], technical=s["phase"],
                  observation=observation, audit_sha256=audit_sha, events=events, recovery=recovery)
    result["archive_digest"] = sha_obj(result)
    return result


def preview(work, observation, lock=False):
    no_writer(work, allow_closeout_lock=lock)
    entries = inventory(work, lock)
    evidence = capture(work, observation)
    ident = sha_obj([evidence["archive_digest"], entries])
    return dict(evidence=evidence, entries=entries, files=sum(e["kind"]=="file" for e in entries),
                bytes=sum(e.get("bytes",0) for e in entries), manifest_digest=ident,
                confirm="PURGE-"+ident[:24], removes_last_restore_point=True)


def archive_ref(value):
    # Require a separately addressable record, not a file being deleted or a free-form promise.
    need(re.fullmatch(r"(?:ops-thread|incident-record):[A-Za-z0-9][A-Za-z0-9._:/-]{5,180}", value or ""),
         "Use a verified ops-thread:<thread>/<record> or incident-record:<id>; not a path inside the case.")
    return value


def purge(work, observation, token, recorded_digest, ref, acknowledge):
    ref = archive_ref(ref)
    need(acknowledge, "Explicit acknowledgement that the last case restore point will be removed is required.")
    here = P.cwd().resolve()
    need(here != work and work not in here.parents, "Start the cleanup process outside the case.")
    marker_at(work)
    no_writer(work)
    fd = os.open(work / CLEAN, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    removed = 0
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    try:
        plan = preview(work, observation, lock=True)
        need(token == plan["confirm"] and recorded_digest == plan["evidence"]["archive_digest"],
             "Preview or archive digest mismatch. No deletion performed.")
        emit("cleanup_started","按已确认清单开始删除。","Deleting the confirmed manifest.",
             ref=ref, manifest_digest=plan["manifest_digest"], archive_digest=recorded_digest,
             files=plan["files"], bytes=plan["bytes"])
        def rank(e):
            p=e["path"]
            if p==MARKER:return 4
            if p in {"audit.jsonl","agent-handoff.json","state.json","plan.json"}:return 2
            if p.startswith("checkpoint-before-apply") or p=="snapshot/thread_history_1.sqlite":return 3
            return 0
        for e in sorted((x for x in plan["entries"] if x["kind"]=="file"), key=rank):
            target = work / e["path"]
            need(safe_asset(target,work) == "file" and target.stat().st_size == e["bytes"]
                 and guard.digest(target) == e["sha256"], "An entry changed: "+e["path"])
            target.unlink()
            removed += 1
            emit("removed","已删除。","Removed.",path=e["path"],bytes=e["bytes"])
        for e in sorted((x for x in plan["entries"] if x["kind"]=="dir"),key=lambda x:x["path"].count("/"),reverse=True):
            target=work/e["path"]
            need(safe_asset(target,work)=="dir","Unexpected directory.")
            target.rmdir()
        (work/CLEAN).unlink()
        work.rmdir()
        need(not work.exists(),"Case directory still exists.")
        emit("cleanup_complete","后勤清理完成；从终端报告结案。","Closeout complete; report from this terminal output.",
             files=removed,bytes=plan["bytes"],archive_ref=ref,archive_digest=recorded_digest,case=str(work))
    except Exception:
        if removed:
            emit("partial_stop","清理部分完成；保存终端结果，不要重跑。","Partial cleanup; retain this output and do not rerun.",files_removed=removed)
        raise
    finally:
        marker=work/CLEAN
        if marker.is_file():
            marker.unlink()


def main():
    a = argparse.ArgumentParser(description=__doc__)
    sub = a.add_subparsers(dest="step", required=True)
    for name in ("init-case","readback","preview","purge"):
        sp=sub.add_parser(name)
        sp.add_argument("--work",required=name == "init-case", help="Managed SQLite case directory.")
        if name != "init-case":
            sp.add_argument("--source-work", help="Owned JSONL stage directory; can be used with or without --work.")
            sp.add_argument("--observation",required=True,choices=["client-and-db-confirmed","operator-verified-rollback","not-applied"])
        if name == "purge":
            sp.add_argument("--confirm",required=True)
            sp.add_argument("--archive-digest",required=True)
            sp.add_argument("--archive-ref",required=True)
            sp.add_argument("--remove-last-restore-point",action="store_true")
    x=a.parse_args()
    if x.step=="init-case":
        emit("case_ready","已初始化专用事故目录。","Managed case created.",**init_case(x.work))
        return
    if not (x.work or x.source_work):
        a.error("Supply --work (SQLite), --source-work (JSONL), or both.")
    if x.source_work:
        module_path = P(__file__).resolve().with_name("source_closeout.py")
        spec = importlib.util.spec_from_file_location("source_closeout", module_path)
        combined = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(combined)
        combined.run(sys.modules[__name__], x)
        return
    p=case_path(x.work)
    if x.step=="readback":
        no_writer(p)
        emit("phase_one_readback","已读回第一阶段审计。先将摘要保存到 Agent 工作历史。","Read phase-one audit. Save this digest in the Agent work record first.",**capture(p,x.observation))
    elif x.step=="preview":
        emit("cleanup_preview","预览：不删除。这包括最后的本地还原点。","Preview only. Includes the last local restore point.",**preview(p,x.observation))
    else:
        purge(p,x.observation,x.confirm,x.archive_digest,x.archive_ref,x.remove_last_restore_point)


if __name__=="__main__":
    try:
        main()
    except (RuntimeError,OSError,ValueError,KeyError) as e:
        emit("stopped","已停止，请核对终端记录。","Stopped; inspect the terminal output.",reason=str(e))
        sys.exit(1)
