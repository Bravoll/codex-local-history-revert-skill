"""Synthetic local files only. Never resolves CODEX_HOME or a real account."""
import importlib.util
import json
import pathlib
import sqlite3
import tempfile
import unittest
import uuid

P = pathlib.Path
script = P(__file__).resolve().with_name("revert_guard.py")
spec = importlib.util.spec_from_file_location("guard", script)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def fresh():
    return str(uuid.uuid4())


class Cases(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-history-")
        self.addCleanup(self.temp.cleanup)
        self.root = P(self.temp.name).resolve()
        self.src = self.root/"live"; self.src.mkdir()
        self.work = self.root/"case"; self.work.mkdir()
        self.db = self.src/"thread_history_1.sqlite"
        self.log = self.src/"rollout.jsonl"
        self.thread, self.turn, self.keep, self.other, self.ot = [fresh() for _ in range(5)]
        lines = [dict(type="session_meta",payload={"id":self.thread}),
                 dict(type="event_msg",payload={"turn_id":self.keep}),
                 dict(type="event_msg",payload={"type":"task_complete","turn_id":self.keep})]
        prefix = "".join(json.dumps(x, separators=(",",":"))+"\n" for x in lines).encode()
        self.log.write_bytes(prefix)
        self.n, self.lines = len(prefix), len(lines)
        self.old = (self.n+200, self.lines+2)
        self.original = g.digest(self.log)
        with g.connect(self.db, "rwc") as c:
            for t, cols in g.EXPECTED_COLS.items():
                primary = g.TABLES[t]
                c.execute("create table "+t+"("+",".join(cols.split())+", primary key("+primary+"))")
            for tid, rid, ord, start, end in (
                (self.thread,self.keep,1,50,self.n),(self.thread,self.turn,4,self.n+20,self.old[0]),
                (self.other,self.ot,1,10,20)
            ):
                c.execute("insert into thread_turns values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (tid,rid,ord,"failed" if rid==self.turn else "completed",None,0,0,0,None,None,start,ord,end,None,None))
                c.execute("insert into thread_items values(?,?,?,?,?,?,?,?,?,?)",
                          (tid,rid,fresh(),ord,0,'{}',"functionCallOutput" if rid==self.turn else "message",ord,0,0))
            c.execute("insert into thread_history_projection_state values(?,?,?)",(self.thread,*self.old))

    def plan(self, **opts):
        g.snapshot(self.db,self.log,self.thread,self.work)
        return g.make_plan(self.work,self.db,self.log,self.thread,opts.get("target",self.turn),
                           opts.get("keep",self.keep),opts.get("n",self.n),self.lines)

    def test_commit_finish_receipt(self):
        prev = g.digest(self.db)
        p = self.plan()
        self.assertEqual(g.digest(self.db),prev)
        g.mutate(self.work,"apply","APPLY "+self.turn,lab=True)
        self.assertEqual(g.digest(self.log),self.original)
        self.assertEqual(g.state(self.work)["phase"],"awaiting_visual_check")
        g.finish(self.work,"PASS "+self.turn)
        a = g.receipt(self.work,"client-and-db-confirmed")
        self.assertEqual(a["disposition"],"completed")
        self.assertTrue((self.work/g.AUDIT).exists())
        with g.connect(self.db) as c:
            self.assertEqual(g.signature(c),p["after"])
            self.assertEqual(g.turns(c,self.other)[0][0],self.ot)

    def test_exact_rollback(self):
        p=self.plan()
        g.mutate(self.work,"apply","APPLY "+self.turn,lab=True)
        g.mutate(self.work,"rollback","ROLLBACK "+self.turn,lab=True)
        with g.connect(self.db) as c:
            self.assertEqual(g.signature(c),p["before"])
        self.assertEqual(g.state(self.work)["phase"],"rolled_back")

    def test_wrong_id_wrong_token(self):
        self.plan()
        with self.assertRaisesRegex(RuntimeError,"confirmation"):
            g.mutate(self.work,"apply","APPLY "+self.keep,lab=True)
        self.assertFalse((self.work/g.BACKUP).exists())

    def test_live_adapter_refuses_non_windows(self):
        if g.os.name != "nt":
            self.plan()
            with self.assertRaisesRegex(RuntimeError,"Windows-only"):
                g.mutate(self.work,"apply","APPLY "+self.turn)

    def test_newer_turn_blocks_preview(self):
        with g.connect(self.db, "rwc") as c:
            c.execute("update thread_turns set rollout_ordinal=8 where thread_id=? and turn_id=?",(self.thread,self.keep))
        with self.assertRaisesRegex(RuntimeError,"not the last"):
            self.plan()

    def test_jsonl_mismatch_blocks_preview(self):
        with self.assertRaisesRegex(RuntimeError,"retained prefix"):
            self.plan(n=self.n+1)

    def test_changed_jsonl_blocks_apply(self):
        self.plan()
        with self.log.open("ab") as f:f.write(b'{"type":"new_turn"}\n')
        with self.assertRaisesRegex(RuntimeError,"JSONL changed"):
            g.mutate(self.work,"apply","APPLY "+self.turn,lab=True)
        self.assertFalse((self.work/g.BACKUP).exists())

    def test_new_other_history_blocks_rollback(self):
        self.plan()
        g.mutate(self.work,"apply","APPLY "+self.turn,lab=True)
        with g.connect(self.db, "rwc") as c:
            c.execute("update thread_turns set error_json='new' where thread_id=?",(self.other,))
        with self.assertRaisesRegex(RuntimeError,"cannot roll back"):
            g.mutate(self.work,"rollback","ROLLBACK "+self.turn,lab=True)

    def test_interrupted_state_reconcile(self):
        p=self.plan()
        g.mutate(self.work,"apply","APPLY "+self.turn,lab=True)
        g.set_state(self.work,"apply_pending",p["id"])
        self.assertEqual(g.reconcile(self.work)["phase"],"awaiting_visual_check")
        g.set_state(self.work,"rollback_pending",p["id"])
        self.assertEqual(g.reconcile(self.work)["phase"],"awaiting_visual_check")

    def test_wal_snapshot_reads_committed_records(self):
        with g.connect(self.db, "rwc") as writer:
            writer.execute("pragma journal_mode=WAL")
            writer.execute("pragma wal_autocheckpoint=0")
            writer.execute("update thread_turns set status='changed-in-wal' where turn_id=?",(self.turn,))
            writer.commit()
            facts=g.inspect(self.db,self.log,self.thread,self.work)
            self.assertEqual(facts["recent_turns"][0]["status"],"changed-in-wal")

    def test_unrecognized_schema_blocks(self):
        with g.connect(self.db, "rwc") as c:
            c.execute("alter table thread_items add column new_client_field text")
        with self.assertRaisesRegex(RuntimeError,"Unknown schema"):
            self.plan()

    def test_case_root_cannot_be_live(self):
        with self.assertRaisesRegex(RuntimeError,"separate"):
            g.scopes(self.db,self.log,self.src/"unsafe")

    def test_receipt_requires_disposition_and_keeps_log(self):
        self.plan()
        with self.assertRaisesRegex(RuntimeError,"disposition"):
            g.receipt(self.work,"client-and-db-confirmed")
        self.assertTrue((self.work/g.AUDIT).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
