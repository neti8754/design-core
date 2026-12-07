"""Lifecycle and connection fixtures in disposable project Git repos only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import test_work_index
import prototype as p

class PrototypeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"project"
        self.root.mkdir()
        self.git("init","-q")
        self.git("config","core.autocrlf","false")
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
        usage=p.components.initial()
        usage["screens"]={"home":[]}
        usage["sourceException"]={"reason":"Layout-only lifecycle fixture", "userApproval":"Synthetic fixture approval"}
        self.write(p.components.USAGE,usage)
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


    def locked_component(self, render):
        self.populate()
        m=p.manifest(self.root)
        ident="mcpcn/aspect-ratio"
        work=p.ROOT
        commit=p.git(work,"rev-parse","refs/tags/design-core/v1.0.0^{commit}")
        prefix=f"components/{ident}/implementations/react/"
        build=json.loads(p.components.git_blob(work,commit,prefix+"implementation.json"))
        m["dependencies"]["components"]=[{
            "id":ident, "platform":"react", "commit":commit, **{key:build[key] for key in
                ("contractVersion","sourceCommit","corrections")},
            "implementationVersion":build["version"],
        }]
        self.write(p.MANIFEST,m)
        dest="prototype/vendor/ratio"
        for name in p.git(work,"ls-tree","-r","--name-only",commit,"--",prefix+"src").splitlines():
            self.write(dest+"/"+name.removeprefix(prefix+"src/"),"").write_bytes(
                p.components.git_blob(work,commit,name))
        usage=p.components.initial()
        usage["implementations"]={ident:dest}
        usage["screens"]={"home":[ident]}
        self.write(p.components.USAGE,usage)
        code=m["entryPath"]
        markers=(self.root/code).read_text(encoding="utf-8")
        self.write(code, "import { AspectRatio as Ratio } from '../vendor/ratio/index.js';\n"+
                   markers.split("export default")[0]+"export default function App() { "+render+" }\n")
        return code, usage

    def test_empty_component_list_requires_explicit_exception(self):
        self.populate()
        self.write(p.components.USAGE,{**p.components.initial(),"screens":{"home":[]}})
        with self.assertRaisesRegex(ValueError,"No React component from the locked source"):
            p.checklist(self.root)

    def test_verified_component_render_and_approval(self):
        self.locked_component("return <Ratio ratio={1} />;")
        checks=p.checklist(self.root)
        self.assertIn("component-use/home/mcpcn/aspect-ratio",checks)
        self.verify()
        self.commit("using pinned component")
        self.assertEqual(p.approve(self.root,"Fixture approval")["status"],"approved")

    def test_import_without_render_and_shadowed_import_rejected(self):
        for render in ["return <main />;", "const Ratio=() => null; return <Ratio />;"]:
            with self.subTest(render=render):
                self.locked_component(render)
                with self.assertRaisesRegex(ValueError,"not rendered"):
                    p.checklist(self.root)

    def test_component_in_unreachable_file_is_rejected(self):
        code,_=self.locked_component("return <Ratio />;")
        app=self.root/code
        self.write("prototype/src/Unused.jsx", "import { AspectRatio as Ratio } from '../vendor/ratio/index.js';\n"
                   "export default function Unused() { return <Ratio />; }")
        self.write(code,app.read_text(encoding="utf-8").split("export default")[0]+
                   "export default function App() { return <main />; }")
        with self.assertRaisesRegex(ValueError,"not rendered"):
            p.checklist(self.root)

    def test_changed_vendor_bytes_rejected(self):
        self.locked_component("return <Ratio />;")
        self.write("prototype/vendor/ratio/index.css","/* substitution */")
        with self.assertRaisesRegex(ValueError,"Vendored React source differs"):
            p.checklist(self.root)

    def test_direct_native_substitute_and_stale_exception(self):
        code,usage=self.locked_component("return <><Ratio /><button>Substitute</button></>;")
        with self.assertRaisesRegex(ValueError,"Unapproved local UI substitute button"):
            p.checklist(self.root)
        usage["nativeExceptions"]=[{"file":code,"control":"button",
            "reason":"Intentional fallback in the isolated fixture","userApproval":"Synthetic fixture approval"}]
        self.write(p.components.USAGE,usage)
        p.checklist(self.root)
        usage["nativeExceptions"][0]["control"]="input"
        self.write(p.components.USAGE,usage)
        with self.assertRaisesRegex(ValueError,"Unapproved local UI substitute button"):
            p.checklist(self.root)

    def test_computed_factory_alias_and_aria_role(self):
        code,_=self.locked_component("return h('main',null,h(Ratio),h('div',{role:'button'}));")
        app=self.root/code
        self.write(code,"import React from 'react'; const h = React.createElement;\n"+
                   app.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError,"Unapproved local UI substitute role:button"):
            p.checklist(self.root)

    def test_independent_component_does_not_count_as_a_locked_source(self):
        self.populate()
        m=p.manifest(self.root)
        m["dependencies"]["components"]=[{
            "id":"design-core/independent", "platform":"react", "commit":"a"*40, "sourceCommit":None,
            "contractVersion":"1.0.0", "implementationVersion":"1.0.0",
            "corrections":{"revision":p.digest(p.canon([])),"applied":[]}
        }]
        self.write(p.MANIFEST,m)
        with self.assertRaisesRegex(ValueError,"Independent reusable components"):
            p.checklist(self.root)

    def test_external_ui_substitute_is_rejected(self):
        code,_=self.locked_component("return <><Ratio /><ForeignButton /></>;")
        app=self.root/code
        self.write(code,"import { Button as ForeignButton } from 'another-ui-kit';\n" +
                   app.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError,"Unapproved local UI substitute external:another-ui-kit"):
            p.checklist(self.root)

    def test_allow_exact_vendored_simulation_only(self):
        code,usage=self.locked_component("return <><Ratio /><SimulationToolbar /></>;")
        m=p.manifest(self.root)
        work=p.ROOT
        commit=p.git(work,"rev-parse","refs/tags/design-core/v1.0.0^{commit}")
        m["dependencies"]["simulation"]["commit"]=commit
        self.write(p.MANIFEST,m)
        folder="prototype/vendor/simulation"
        for name in ("index.js","store.js","styles.css"):
            self.write(folder+"/"+name,"").write_bytes(
                p.components.git_blob(work,commit,"simulation/src/"+name))
        usage["simulationSource"]=folder
        self.write(p.components.USAGE,usage)
        app=self.root/code
        self.write(code,"import { SimulationToolbar } from '../vendor/simulation/index.js';\n" +
                   app.read_text(encoding="utf-8"))
        p.checklist(self.root)
        self.write(folder+"/index.js","export function SimulationToolbar() {}")
        with self.assertRaisesRegex(ValueError,"Vendored simulation differs"):
            p.checklist(self.root)

    def approve_legacy_fixture(self):
        (self.root/p.components.USAGE).unlink()
        strict_checklist=p.checklist
        def old_checklist(root, historical=False):
            cases=strict_checklist(root,historical=historical)
            cases.pop("review/component-style-parity",None)
            return cases
        with mock.patch.object(p.components,"audit",return_value={}), mock.patch.object(p,"checklist",old_checklist):
            self.verify()
            self.commit("fixture predating component-usage policy")
            return p.approve(self.root,"Fixture historical approval")

    def test_legacy_snapshot_stays_readable_and_next_draft_applies_gate(self):
        self.populate()
        self.approve_legacy_fixture()
        self.assertEqual(p.resolve_approved(self.root,"1.0.0")[1]["status"],"approved")
        p.next_draft(self.root,"patch")
        with self.assertRaisesRegex(ValueError,"Declare locked component usages"):
            p.checklist(self.root)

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
