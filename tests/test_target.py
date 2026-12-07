"""End-to-end target workflow on temporary Git repositories only."""
import json
from pathlib import Path
import sys
import unittest
import test_prototype
import target as t
import test_component_build

class TargetTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_prototype.PrototypeTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root
        self.fixture.approved()
        self.write=self.fixture.write
        self.commit=self.fixture.commit
        self.git=self.fixture.git

    def init(self):
        return t.init(self.root,"1.0.0","android",["app/src","app/build.json"],["app/tests"],"Explicit test implementation request")

    def populate(self):
        self.init()
        self.write("app/src/Screen.kt","// @dc-target save.button\n// @dc-target save.action\n// @dc-target profile\n// @dc-unconnected\nfun screen() {}")
        self.write("app/build.json",{"fixture":"target"})
        self.write("app/tests/run.py","from pathlib import Path\nPath('design-core-target/evidence/results.txt').write_text('fixture result')\n")
        rows=t.read(self.root,t.CONNECTIONS)
        for row in rows:row["uiRefs"]=["app/src/Screen.kt"]
        self.write(t.CONNECTIONS,rows)

    def verify(self,final=False):
        _,checks,*_=t.validate(self.root,final)
        path=self.write("coverage.json",{key:{"result":"passed","evidence":["design-core-target/evidence/results.txt"]} for key in checks})
        try:return t.verify(self.root,final,path,[sys.executable,"app/tests/run.py"],"Isolated authorized fixture" if final else None)
        finally:path.unlink()

    def ui_ready(self):
        self.populate();self.verify();self.commit("verified UI")
        return t.begin_integration(self.root)

    def connect(self):
        self.write("app/src/Screen.kt","// @dc-target save.button\n// @dc-target save.action\n// @dc-target profile\nfun screen() {}")
        self.write("app/src/Adapter.kt","// @dc-target save.button\n// @dc-target save.action\n// @dc-target profile\nfun adapter() {}")
        rows=t.read(self.root,t.CONNECTIONS)
        for row in rows:row.update(status="connected",implementationRefs=["app/src/Adapter.kt"])
        self.write(t.CONNECTIONS,rows)

    def finish(self):
        self.ui_ready();self.connect();self.verify(True);self.commit("final verified")
        return t.approve(self.root,"Explicit app approval")

    def test_approved_selection_only(self):
        with self.assertRaises(ValueError):
            t.init(self.root,"9.0.0","android",["app/src"],["app/tests"],"request")
        self.assertFalse((self.root/t.DIR).exists())
        m=self.init()
        self.assertEqual(m["phase"],"ui")
        self.assertEqual(m["prototype"]["commit"],self.git("rev-parse","prototype/v1.0.0^{commit}"))

    def test_integration_requires_ui_verification(self):
        self.populate();self.commit("draft UI")
        with self.assertRaisesRegex(ValueError,"UI must be verified"):t.begin_integration(self.root)

    def test_no_simulation_in_target(self):
        self.populate()
        self.write("app/src/Bad.kt","// SimulationToolbar")
        with self.assertRaisesRegex(ValueError,"Simulation or mock"):t.validate(self.root)

    def test_unfinished_connections_rejected(self):
        self.ui_ready()
        with self.assertRaisesRegex(ValueError,"Unconnected production"):t.validate(self.root,True)
        self.write("app/src/Screen.kt","// @dc-target save.button\n// @dc-target save.action\n// @dc-target profile\nfun screen() {}")
        with self.assertRaisesRegex(ValueError,"Unfinished"):t.validate(self.root,True)

    def test_initial_ui_cannot_claim_real_connections(self):
        self.populate();self.connect()
        with self.assertRaisesRegex(ValueError,"Initial UI gate"):self.verify()

    def test_missing_unknown_markers(self):
        self.populate()
        self.write("app/src/Screen.kt","// @dc-target unknown")
        with self.assertRaisesRegex(ValueError,"markers must match"):t.validate(self.root)

    def test_overlapping_roots_rejected(self):
        self.populate();m=t.read(self.root,t.MANIFEST);m["productionPaths"]=["app"]
        self.write(t.MANIFEST,m)
        with self.assertRaisesRegex(ValueError,"overlap"):t.validate(self.root)

    def test_releases_and_restore(self):
        result=self.finish()
        self.assertEqual(result["tag"],"app/v1.0.0")
        self.assertEqual(t.releases(self.root)[0]["commit"],result["commit"])
        m=t.next_version(self.root,"minor")
        self.assertEqual(m["version"],"1.1.0")
        self.assertEqual(m["status"],"draft")
        self.assertEqual(self.git("rev-parse","app/v1.0.0^{commit}"),result["commit"])
        dest=Path(self.fixture.tmp.name)/"restored"
        t.restore(self.root,"1.0.0",dest)
        self.assertEqual(t.read(dest,t.MANIFEST)["version"],"1.0.0")
        self.assertEqual(t.read(self.root,t.MANIFEST)["version"],"1.1.0")

    def test_no_final_without_environment(self):
        self.ui_ready();self.connect()
        path=self.write("coverage.json",{})
        with self.assertRaisesRegex(ValueError,"test environment"):
            t.verify(self.root,True,path,[sys.executable,"app/tests/run.py"])

    def test_ui_evidence_tamper_blocks_integration(self):
        self.populate();self.verify()
        self.write("design-core-target/evidence/results.txt","changed")
        self.commit("tampered")
        with self.assertRaisesRegex(ValueError,"evidence changed"):t.begin_integration(self.root)

    def test_no_target_approval_without_final(self):
        self.ui_ready();self.commit("integration")
        with self.assertRaises(ValueError):t.approve(self.root,"Approved")
        self.assertEqual(t.releases(self.root),[])

    def test_final_evidence_tamper(self):
        self.ui_ready();self.connect();self.verify(True)
        self.write("design-core-target/evidence/results.txt","changed")
        self.commit("tampered final")
        with self.assertRaisesRegex(ValueError,"evidence changed"):t.approve(self.root,"Approved")

    def test_empty_component_plan(self):
        self.init()
        self.assertEqual(t.component_plan(self.root),[])
        result=t.handoff(self.root)
        self.assertEqual(len(result["connections"]),3)
        self.assertEqual(result["connections"][0]["requirement"]["targetBehavior"],"real")

class MappingTests(unittest.TestCase):
    def test_local_and_omitted_bindings(self):
        proto=test_prototype.PrototypeTests();proto.setUp();self.addCleanup(proto.doCleanups)
        rows=proto.populate()
        for key,mode,target in [("close","local","local"),("tool","local","omit")]:
            row=dict(id=key,kind="action",prototypeBehavior=mode,targetBehavior=target,
                     description="fixture",trigger="click",expected="local",states=["default"],errors=[],
                     codeRefs=["prototype/src/App.jsx"],realTarget=None)
            if target=="omit":row["omitReason"]="Prototype-only tool"
            rows.append(row)
        proto.write(t.p.CONNECTIONS,{"schemaVersion":"1.0.0","entries":rows})
        path=proto.root/"prototype/src/App.jsx"
        path.write_text(path.read_text()+"\n// @dc-binding close\n// @dc-binding tool")
        proto.verify();proto.commit("verified");t.p.approve(proto.root,"Approved")
        t.init(proto.root,"1.0.0","android",["app/src"],["app/tests"],"Explicit request")
        proto.write("app/src/Screen.kt","// @dc-target save.button\n// @dc-target save.action\n// @dc-target profile\n// @dc-target close")
        proto.write("app/tests/test.py","fixture")
        records=t.read(proto.root,t.CONNECTIONS)
        for row in records:
            if row["id"]=="tool":continue
            row.update(uiRefs=["app/src/Screen.kt"],implementationRefs=["app/src/Screen.kt"],status="local-implemented" if row["id"]=="close" else "connected")
        proto.write(t.CONNECTIONS,records)
        _,check,*_=t.validate(proto.root,True)
        self.assertIn("omit/tool",check)
        self.assertIn("implementation/close",check)
        path=proto.root/"app/src/Screen.kt"
        path.write_text(path.read_text()+"\n// @dc-target tool")
        with self.assertRaisesRegex(ValueError,"Simulation-only"):t.validate(proto.root,True)

    def test_real_component_gate_and_mapping(self):
        proto=test_prototype.PrototypeTests();proto.setUp();self.addCleanup(proto.doCleanups)
        proto.populate()
        work=test_component_build.BuildTests();work.setUp();self.addCleanup(work.doCleanups)
        work.setup_candidate("android")
        plan=work.plan("android")
        coverage=work.coverage(plan)
        test_component_build.b.verify(work.root,work.id,"android",None,coverage,[sys.executable,"tests/run.py"])
        t.p.git(work.root,"init","-q")
        t.p.git(work.root,"config","user.name","Fixture")
        t.p.git(work.root,"config","user.email","fixture@example.invalid")
        t.p.git(work.root,"add",".");t.p.git(work.root,"commit","-qm","verified fixture component")
        sha=t.p.git(work.root,"rev-parse","HEAD")
        m=t.p.manifest(proto.root)
        m["dependencies"]["components"]=[{"id":work.id,"platform":"react","contractVersion":"1.0.0","implementationVersion":"1.0.0","commit":sha,"sourceCommit":None,"corrections":t.c.receipt(t.c.plan({"general":{"active":[]}}))}]
        # This target fixture exercises a previously approved prototype and an actual verified Android mapping.
        proto.write(t.p.MANIFEST,m);proto.approve_legacy_fixture()
        t.init(proto.root,"1.0.0","android",["app/src"],["app/tests"],"Request")
        self.assertEqual(t.component_plan(proto.root,work_root=work.root)[0]["decision"],"reuse")
        row=t.record_component(proto.root,work.id,work_root=work.root)
        self.assertEqual(row["platform"],"android")
        self.assertEqual(row["commit"],sha)
        self.assertEqual(t.record_component(proto.root,work.id,work_root=work.root),row)
        self.assertEqual(len(t.read(proto.root,t.MAPPING)),1)
        (work.root/work.base/"implementations/android/src/entry.txt").write_text("changed")
        self.assertEqual(t.component_plan(proto.root,work_root=work.root)[0]["decision"],"rebuild")

if __name__=="__main__":unittest.main()
