"""Lifecycle and connection fixtures in disposable project Git repos only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import test_work_index
import prototype as p

class PrototypeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"project"
        self.root.mkdir()
        self.git("init","-q")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","fixture@example.invalid")
        self.write("README.md","Fixture")
        self.commit("initial")
        p.project(self.root)
        p.init(self.root,"Fixture","a"*40)

    def git(self,*args):
        return p.git(self.root,*args)

    def write(self,path,data):
        f=self.root/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(data if isinstance(data,str) else json.dumps(data),encoding="utf-8")
        return f

    def commit(self,message):
        self.git("add",".")
        self.git("commit","-qm",message)

    def populate(self):
        m=p.manifest(self.root)
        m.update(entryPath="prototype/src/App.jsx",screens=[{
            "id":"home","name":"Home","states":["empty","filled"],"codeRefs":["prototype/src/App.jsx"]}],
            flows=[{"id":"save","name":"Save","steps":["Fill form","Save"],"expected":"Saved"}])
        self.write(p.MANIFEST,m)
        self.write("prototype/src/App.jsx","// @dc-binding save.button\n// @dc-binding save.action\n// @dc-binding profile\nexport default function App() {}")
        self.write("prototype/package.json",{"dependencies":{"react":"19.3.1","react-dom":"19.3.1"},"scripts":{"dev":"fixture","test":"fixture"}})
        self.write("prototype/package-lock.json",{})
        self.write("prototype/tests/run.py","from pathlib import Path\nPath('evidence/results.txt').write_text('fixture measured')\n")
        rows=[]
        def row(id,kind,prototypeBehavior,targetBehavior,**extra):
            return dict(id=id,kind=kind,prototypeBehavior=prototypeBehavior,targetBehavior=targetBehavior,
                        description="fixture",trigger="click or render",expected="fixture outcome",
                        states=["empty","ready"],errors=["failure"],codeRefs=["prototype/src/App.jsx"],
                        realTarget="Backend" if targetBehavior=="real" else None,**extra)
        rows=[row("save.button","button","mock","real",invokes=["save.action"]),
              row("save.action","action","mock","real",bindingId="save"),
              row("profile","data","mock","real",bindingId="profile")]
        self.write(p.CONNECTIONS,{"schemaVersion":"1.0.0","entries":rows,"noConnectionsReason":None})
        self.write(p.BINDINGS,[dict(id=id,kind=kind,description="fixture",realTarget="Backend",cleanBehavior="empty") for id,kind in [("save","action"),("profile","data")]])
        return rows

    def verify(self):
        checks=p.checklist(self.root)
        path=self.write("coverage.json",{key:{"result":"passed","evidence":["prototype/evidence/results.txt"]} for key in checks})
        try:
            return p.verify(self.root,path,[sys.executable,"tests/run.py"])
        finally:
            path.unlink()

    def approved(self):
        self.populate()
        self.verify()
        self.commit("verified draft")
        return p.approve(self.root,"User approved fixture")

    def test_init_draft_no_overwrite(self):
        self.assertEqual(p.manifest(self.root)["version"],"1.0.0")
        self.assertEqual(p.manifest(self.root)["status"],"draft")
        self.assertEqual(p.tags(self.root),[])
        with self.assertRaisesRegex(ValueError,"already exists"):
            p.init(self.root,"Other","b"*40)
        self.commit("initial draft")
        with self.assertRaisesRegex(ValueError,"draft"):
            p.next_draft(self.root,"minor")

    def test_approval_lifecycle_and_restore(self):
        result=self.approved()
        self.assertEqual(result["version"],"1.0.0")
        self.assertEqual(self.git("cat-file","-t","refs/tags/prototype/v1.0.0"),"tag")
        self.assertEqual(p.tags(self.root)[0]["commit"],result["commit"])
        first=self.git("show","prototype/v1.0.0:"+p.MANIFEST)
        self.assertEqual(json.loads(first)["status"],"approved")
        again=p.approve(self.root,"User approved fixture")
        self.assertEqual(result,again)
        draft=p.next_draft(self.root,"minor")
        self.assertEqual(draft["version"],"1.1.0")
        self.assertEqual(p.manifest(self.root)["base"]["commit"],result["commit"])
        self.assertEqual(self.git("show","prototype/v1.0.0:"+p.MANIFEST),first)
        with self.assertRaisesRegex(ValueError,"stale"):
            p.check_receipt(self.root)
        self.verify();self.commit("minor draft");result2=p.approve(self.root,"User approved minor")
        self.assertEqual(result2["version"],"1.1.0")
        recovered=Path(self.tmp.name)/"restored"
        p.restore(self.root,"1.0.0",recovered)
        self.assertEqual(p.manifest(recovered)["version"],"1.0.0")
        self.assertEqual(p.manifest(self.root)["version"],"1.1.0")

    def test_older_alternative_new_worktree(self):
        self.approved()
        p.next_draft(self.root,"minor")
        self.verify();self.commit("minor");p.approve(self.root,"Approved minor")
        with self.assertRaisesRegex(ValueError,"worktree"):
            p.next_draft(self.root,"minor","1.0.0")
        dest=Path(self.tmp.name)/"alternative"
        result=p.next_draft(self.root,"major","1.0.0",dest)
        self.assertEqual(result["version"],"2.0.0")
        self.assertEqual(p.manifest(dest)["base"]["version"],"1.0.0")
        self.assertEqual(p.manifest(self.root)["version"],"1.1.0")

    def test_patch_after_minor(self):
        self.approved();p.next_draft(self.root,"minor")
        self.verify();self.commit("minor");p.approve(self.root,"Minor approved")
        self.assertEqual(p.next_draft(self.root,"patch")["version"],"1.1.1")

    def test_missing_approval_or_tests_rejected(self):
        self.populate();self.commit("unverified")
        with self.assertRaisesRegex(ValueError,"approval"):
            p.approve(self.root,"")
        with self.assertRaisesRegex(ValueError,"Missing/unsafe JSON"):
            p.approve(self.root,"Confirmed")
        self.assertEqual(p.tags(self.root),[])

    def test_dirty_work_rejected(self):
        self.populate();self.verify()
        with self.assertRaisesRegex(ValueError,"Commit all"):
            p.approve(self.root,"Confirmed")

    def test_ignored_untracked_input_rejected(self):
        self.populate()
        self.write("prototype/.gitignore","ignored.txt\n")
        self.write("prototype/ignored.txt","untracked dependency")
        self.verify();self.commit("draft")
        with self.assertRaisesRegex(ValueError,"not tracked"):
            p.approve(self.root,"Confirmed")

    def test_changed_evidence_rejected(self):
        self.populate();self.verify()
        self.write("prototype/evidence/results.txt","tampered")
        self.commit("draft")
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            p.approve(self.root,"Confirmed")

    def test_undocumented_button_rejected(self):
        rows=self.populate();rows.pop(0)
        self.write(p.CONNECTIONS,{"schemaVersion":"1.0.0","entries":rows})
        with self.assertRaisesRegex(ValueError,"Undocumented code binding"):
            p.checklist(self.root)

    def test_button_real_target_mismatch(self):
        rows=self.populate();rows[0].update(targetBehavior="local",realTarget=None)
        self.write(p.CONNECTIONS,{"schemaVersion":"1.0.0","entries":rows})
        with self.assertRaisesRegex(ValueError,"Button target"):
            p.checklist(self.root)

    def test_unknown_simulation_binding_rejected(self):
        self.populate()
        bindings=json.loads((self.root/p.BINDINGS).read_text())
        bindings.append(dict(id="unlisted",kind="data",description="fixture",realTarget="backend",cleanBehavior="empty"))
        self.write(p.BINDINGS,bindings)
        with self.assertRaisesRegex(ValueError,"not documented"):
            p.checklist(self.root)

    def test_missing_check_rejected(self):
        self.populate()
        f=self.write("coverage.json",{})
        with self.assertRaisesRegex(ValueError,"every required"):
            p.verify(self.root,f,[sys.executable,"tests/run.py"])

    def test_test_failure_receipt_not_written(self):
        self.populate()
        f=self.write("coverage.json",{})
        with self.assertRaisesRegex(ValueError,"tests failed"):
            p.verify(self.root,f,[sys.executable,"-c","raise SystemExit(1)"])
        self.assertFalse((self.root/p.RECEIPT).exists())

    def test_tag_with_fake_approval_rejected(self):
        self.populate()
        m=p.manifest(self.root);m.update(status="approved",approval="Fake")
        self.write(p.MANIFEST,m);self.commit("fake")
        self.git("tag","-a","prototype/v1.0.0","-m","fake")
        with self.assertRaisesRegex(ValueError,"Missing/unsafe JSON"):
            p.resolve_approved(self.root,"1.0.0")

if __name__=="__main__":
    unittest.main()
