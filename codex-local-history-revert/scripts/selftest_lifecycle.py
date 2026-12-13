"""Synthetic closeout tests; no real Codex directory is opened."""
import contextlib
import importlib.util
import io
import pathlib
import unittest

P=pathlib.Path
D=P(__file__).resolve().parent

def module(name):
    spec=importlib.util.spec_from_file_location(name,D/(name+".py"))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

l=module("lifecycle")
legacy_fixture=module("selftest")
O="client-and-db-confirmed"


class Closeout(unittest.TestCase):
    def setUp(self):
        f=legacy_fixture.Cases("test_exact_rollback")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        parent=f.root/"incidents"
        parent.mkdir()
        self.work=parent/"codex-revert-synthetic"
        l.init_case(self.work)
        f.work=self.work
        f.plan()
        l.guard.mutate(self.work,"apply","APPLY "+f.turn,lab=True)
        l.guard.finish(self.work,"PASS "+f.turn)
        l.guard.audit(self.work,"wizard_closed")

    def run_purge(self,p,ack=True,ref="ops-thread:maintenance/record123",archive=None):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            l.purge(self.work,O,p["confirm"],archive or p["evidence"]["archive_digest"],ref,ack)
        return out.getvalue()

    def test_full_closeout(self):
        database=l.guard.digest(self.f.db)
        source=l.guard.digest(self.f.log)
        plan=l.preview(self.work,O)
        self.assertTrue(plan["removes_last_restore_point"])
        self.assertTrue(any(e["path"]=="audit.jsonl" for e in plan["entries"]))
        self.assertEqual(len(plan["evidence"]["audit_sha256"]),64)
        out=self.run_purge(plan)
        self.assertIn("cleanup_complete",out)
        self.assertFalse(self.work.exists())
        self.assertEqual(l.guard.digest(self.f.db),database)
        self.assertEqual(l.guard.digest(self.f.log),source)

    def test_archive_digest_drift_stops(self):
        p=l.preview(self.work,O)
        l.guard.audit(self.work,"wizard_closed")
        with self.assertRaisesRegex(RuntimeError,"digest mismatch"):
            self.run_purge(p)
        self.assertTrue((self.work/"audit.jsonl").is_file())

    def test_last_checkpoint_requires_specific_approval(self):
        p=l.preview(self.work,O)
        with self.assertRaisesRegex(RuntimeError,"last case restore point"):
            self.run_purge(p,ack=False)
        self.assertTrue((self.work/l.guard.BACKUP).exists())

    def test_unknown_file_refused(self):
        (self.work/"unexpected.txt").write_text("not managed")
        with self.assertRaisesRegex(RuntimeError,"Unrecognized file"):
            l.preview(self.work,O)

    def test_wizard_still_open(self):
        (self.work/l.WIZARD).touch()
        with self.assertRaisesRegex(RuntimeError,"writer marker"):
            l.preview(self.work,O)

    def test_invalid_archive_location(self):
        p=l.preview(self.work,O)
        with self.assertRaisesRegex(RuntimeError,"verified ops-thread"):
            self.run_purge(p,ref=str(self.work/"audit.jsonl"))

    def test_wrong_observation(self):
        with self.assertRaisesRegex(RuntimeError,"operator verification"):
            l.preview(self.work,"operator-verified-rollback")

    def test_readback_creates_no_new_file(self):
        b=sorted(p.name for p in self.work.iterdir())
        result=l.capture(self.work,O)
        self.assertEqual(b,sorted(p.name for p in self.work.iterdir()))
        self.assertIn("wizard_closed",{x["event"] for x in result["events"]})

    def test_unmanaged_case_refused(self):
        (self.work/l.MARKER).unlink()
        with self.assertRaises(OSError):
            l.preview(self.work,O)

    def test_requires_audited_wizard_exit(self):
        f=self.work/"audit.jsonl"
        f.write_text("\n".join(x for x in f.read_text().splitlines() if "wizard_closed" not in x)+"\n")
        with self.assertRaisesRegex(RuntimeError,"normal first-wizard exit"):
            l.preview(self.work,O)

    def test_unexpected_change_before_purge(self):
        plan=l.preview(self.work,O)
        (self.work/"rehearsal.sqlite").write_bytes(b"modified")
        with self.assertRaisesRegex(RuntimeError,"digest mismatch"):
            self.run_purge(plan)


if __name__=="__main__":
    unittest.main(verbosity=2)
