"""Optional JSONL or combined closeout for lifecycle.py. No second-stage log files."""
import contextlib
import importlib.util
import os
from pathlib import Path
import sqlite3

_spec = importlib.util.spec_from_file_location("rollout_live", Path(__file__).with_name("rollout_live.py"))
source = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source)
tail, guard, path, need = source.tail, source.guard, source.path, source.require
BASE = {tail.STAGE_MARKER, "boundary.json", "original.jsonl", "rehearsal-prefix.jsonl"}


def asset(api, p, parent):
    need(api.safe_asset(p, parent) == "file", "Expected an allowlisted regular file.")
    return {"path": p.name, "kind": "file", "bytes": p.stat().st_size, "sha256": guard.digest(p)}


def sqlite_observe(log, db, boundary, live):
    state_db = path(db.parent / "state_5.sqlite")
    with guard.connect(state_db) as c:
        c.execute("PRAGMA query_only=ON")
        mapped = c.execute("SELECT rollout_path,history_mode FROM threads WHERE id=?",
                           (boundary["thread"],)).fetchone()
        need(mapped and mapped[1] == "paginated" and path(mapped[0]) == log, "Local thread mapping changed.")
    with guard.connect(db) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        guard.shape(c)
        turns = guard.turns(c, boundary["thread"])
        ids = [row[0] for row in turns]
        cursor = guard.projection(c, boundary["thread"])
    if live == "prefix":
        need(ids[:1] == [boundary["last_retained_turn"]] and boundary["target_turn"] not in ids
             and cursor == (boundary["keep_bytes"], boundary["keep_lines"]),
             "SQLite still disagrees with the verified JSONL prefix; keep recovery points.")
    else:
        need(ids[:2] == [boundary["target_turn"], boundary["last_retained_turn"]]
             and cursor and cursor[0] == boundary["source_bytes"] and cursor[1] > boundary["keep_lines"],
             "SQLite no longer matches the original rollout; keep recovery points.")
    return {"last_turn": ids[0], "cursor": list(cursor)}


def check_case(api, work, observation, sqlite_case):
    for name in BASE:
        need(api.safe_asset(work / name, work) == "file", "Missing owned source-stage artifact.")
    log, boundary = tail.read_stage(work)
    plans_present = (work / source.PLAN).exists()
    plan = db = None
    if plans_present:
        need(api.safe_asset(work / source.PLAN, work) == "file", "Unsafe source plan.")
        if (work / source.STATE).exists():
            need(api.safe_asset(work / source.STATE, work) == "file", "Unsafe source state.")
        plan, state, planned_log, db = source.load_plan(work)
        need(planned_log == log and plan["boundary"] == boundary, "Source receipt and operation plan disagree.")
        guard.scopes(db, log, work)
        phase = state["phase"]
    else:
        state, phase = {}, "staged_only"
    expected_states = {"client-and-db-confirmed": ("applied", "prefix"),
                       "operator-verified-rollback": ("rolled_back", "original"),
                       "not-applied": (("ready", "staged_only", "apply_not_applied"), "original")}
    phases, variant = expected_states[observation]
    need(phase in phases if isinstance(phases, tuple) else phase == phases,
         "Source transition is pending, inconsistent or not closed.")
    current = source.at(log)
    need(current == source.expected(boundary, variant), "Live JSONL differs from the verified disposition.")
    need(source.at(work / "original.jsonl") == source.expected(boundary, "original")
         and source.at(work / "rehearsal-prefix.jsonl") == source.expected(boundary, "prefix"),
         "Source recovery points changed.")
    projection = sqlite_observe(log, db, boundary, variant) if db is not None else None
    if sqlite_case is not None:
        need(db is not None and work != sqlite_case and not work.is_relative_to(sqlite_case)
             and not sqlite_case.is_relative_to(work), "Supply distinct sibling maintenance cases with linked plans.")
        p = guard.readj(path(sqlite_case / guard.PLAN))
        need(path(p["db"]) == db and path(p["jsonl"]) == log and
             (p["thread"], p["turn"], p["keep"]) ==
             (boundary["thread"], boundary["target_turn"], boundary["last_retained_turn"])
             and (p["log"]["bytes"], p["log"]["lines"], p["log"]["sha256"]) ==
             (boundary["keep_bytes"], boundary["keep_lines"], boundary["prefix_sha256"]),
             "SQLite and JSONL cases do not describe the same cut.")
    names = set(BASE)
    if plan is not None:
        names.add(source.PLAN)
        if phase != "ready":
            names.add(source.STATE)
    entries = []
    for p in sorted(work.iterdir()):
        need(p.name in names, "Unrecognized file in source case; retain the case.")
        entries.append({**asset(api, p, work), "area": "source-case"})
    need({e["path"] for e in entries} == names, "Source case inventory is incomplete.")
    if plan is not None:
        for action in ("apply", "rollback"):
            staged, previous = source.sibling_paths(log, plan, action)
            old_variant = "original" if action == "apply" else "prefix"
            must_exist = ((action == "apply" and phase in {"applied", "rolled_back"})
                          or (action == "rollback" and phase == "rolled_back"))
            if must_exist:
                need(source.at(previous) == source.expected(boundary, old_variant),
                     "Verified prior-file sidecar changed.")
                entries.append({**asset(api, previous, log.parent), "area": "source-sibling"})
            else:
                need(not previous.exists() and not previous.is_symlink(), "Unexpected sidecar; retain all copies.")
            listed = phase == "apply_not_applied" and action == "apply" and str(staged) in state.get("retained_artifacts", [])
            if listed:
                entries.append({**asset(api, staged, log.parent), "area": "source-sibling"})
            else:
                need(not staged.exists() and not staged.is_symlink(), "Unexpected staged file; retain all copies.")
    evidence = {"case": str(work), "plan_id": plan["id"] if plan else None, "live_path": str(log),
                "thread": boundary["thread"], "target_turn": boundary["target_turn"],
                "retained_turn": boundary["last_retained_turn"], "technical": phase,
                "operation_utc": state.get("utc"), "observation": observation, "live_fingerprint": current,
                "removed_lines": boundary["removed_lines"], "prefix_lines": boundary["keep_lines"],
                "original_sha256": boundary["source_sha256"], "prefix_sha256": boundary["prefix_sha256"],
                "sqlite_observed": projection}
    return evidence, entries, log

def preview(api, work, observation, sqlite_case, *, sqlite_locked=False):
    source_evidence, entries, live = check_case(api, work, observation, sqlite_case)
    sqlite_evidence = None
    if sqlite_case is not None:
        other = api.preview(sqlite_case, observation, lock=sqlite_locked)
        sqlite_evidence = other["evidence"]
        entries += [{**x, "area": "sqlite-case"} for x in other["entries"]]
    if sqlite_case is None and source_evidence["technical"] == "staged_only":
        need(observation == "not-applied", "No source mutation has been recorded.")
    evidence = {"jsonl": source_evidence, "sqlite": sqlite_evidence,
                "source_artifacts": [e for e in entries if e["area"] != "sqlite-case"]}
    evidence["archive_digest"] = api.sha_obj(evidence)
    roots = {"source-case": str(work), "source-sibling": str(live.parent),
             "sqlite-case": str(sqlite_case) if sqlite_case else None}
    ident = api.sha_obj([evidence["archive_digest"], roots, entries])
    return {"evidence": evidence, "roots": roots, "entries": entries, "manifest_digest": ident,
            "confirm": "PURGE-" + ident[:24], "files": sum(e["kind"] == "file" for e in entries),
            "bytes": sum(e.get("bytes", 0) for e in entries), "removes_last_restore_point": True}


@contextlib.contextmanager
def sqlite_lock(api, case):
    if case is None:
        yield
        return
    api.marker_at(case)
    api.no_writer(case)
    marker = case / api.CLEAN
    with marker.open("x", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    identity = marker.stat()
    try:
        yield
    finally:
        if marker.exists():
            need(api.safe_asset(marker, case) == "file" and os.path.samestat(identity, marker.stat()),
                 "Cleanup marker was replaced.")
            marker.unlink()


def purge(api, args, work, sqlite_case):
    ref = api.archive_ref(args.archive_ref)
    need(ref.startswith("ops-thread:"), "Use the verified, private Agent work record for the combined audit.")
    need(args.remove_last_restore_point, "Explicit permission to remove all listed restore points is required.")
    here = Path.cwd().resolve()
    for case in (work, sqlite_case):
        if case is not None:
            need(not here.is_relative_to(case), "Start cleanup outside both case directories.")
    removed = 0
    with source.case_mutex(work):
        live, _ = tail.read_stage(work)
        # No write or delete sharing: a client with a writable live handle blocks cleanup.
        with source.source_mutex(live), source.file_gate(live, share=1) as held:
            try:
                with sqlite_lock(api, sqlite_case):
                    plan = preview(api, work, args.observation, sqlite_case, sqlite_locked=sqlite_case is not None)
                    digest = plan["evidence"]["archive_digest"]
                    need(args.confirm == plan["confirm"] and args.archive_digest == digest,
                         "Preview or archived evidence changed. Nothing deleted.")
                    need(os.path.samestat(os.fstat(held.fileno()), live.stat())
                         and source.fingerprint(held) == plan["evidence"]["jsonl"]["live_fingerprint"],
                         "The protected live rollout changed. Nothing deleted.")
                    roots = {key: Path(value) for key, value in plan["roots"].items() if value is not None}
                    api.emit("cleanup_started", "开始清理已授权清单。", "Cleaning the authorized JSONL/SQLite manifest.",
                             manifest_digest=plan["manifest_digest"], archive_digest=digest,
                             files=plan["files"], bytes=plan["bytes"])
                    def rank(entry):
                        name = Path(entry["path"]).name
                        if name in {tail.STAGE_MARKER, api.MARKER}:
                            return 4
                        if name in {"original.jsonl", "thread_history_1.sqlite"} or name.startswith("checkpoint-before-"):
                            return 3
                        if name in {"audit.jsonl", "state.json", "plan.json", source.PLAN, source.STATE, "boundary.json"}:
                            return 2
                        return 0
                    for entry in sorted((e for e in plan["entries"] if e["kind"] == "file"), key=rank):
                        parent = roots[entry["area"]]
                        target = parent / entry["path"]
                        # Exact entries come from owned case manifests or deterministic source sidecars.
                        need(target != live and not os.path.samefile(target, live)
                             and api.safe_asset(target, parent) == "file"
                             and target.stat().st_size == entry["bytes"]
                             and guard.digest(target) == entry["sha256"],
                             "A listed artifact changed or aliases the live JSONL.")
                        target.unlink()
                        removed += 1
                        api.emit("removed", "已删除清单项目。", "Removed manifest entry.",
                                 area=entry["area"], path=entry["path"], bytes=entry["bytes"])
                    for entry in (e for e in plan["entries"] if e["kind"] == "dir"):
                        parent = roots[entry["area"]]
                        target = parent / entry["path"]
                        need(entry["area"] == "sqlite-case" and entry["path"] == "snapshot"
                             and api.safe_asset(target, parent) == "dir", "Unrecognized directory.")
                        target.rmdir()
                if sqlite_case is not None:
                    sqlite_case.rmdir()
                work.rmdir()
                api.emit("cleanup_complete", "已清理本案产物；生效的会话日志仍保留。",
                         "Case artifacts removed; the active rollout remains in place.",
                         files=removed, bytes=plan["bytes"], archive_ref=ref, archive_digest=digest)
            except Exception:
                if removed:
                    api.emit("partial_stop", "部分清理；保留终端结果，不要直接重跑。",
                             "Partial cleanup: preserve terminal output and do not replay.", files_removed=removed)
                raise


def run(api, args):
    work = api.case_path(args.source_work)
    sqlite_case = api.case_path(args.work) if args.work else None
    try:
        if args.step == "purge":
            purge(api, args, work, sqlite_case)
        elif args.step == "readback":
            result = preview(api, work, args.observation, sqlite_case)
            api.emit("phase_one_readback", "归档本案过程摘要，不保存原会话副本。",
                     "Archive the redacted case audit, not copies of the conversation.", **result["evidence"])
        else:
            api.emit("cleanup_preview", "仅预览；含本案最后还原点。",
                     "Preview only; includes the case restore points.", **preview(api, work, args.observation, sqlite_case))
    except sqlite3.Error as exc:
        raise RuntimeError(f"Read-only SQLite verification stopped: {exc}") from exc
