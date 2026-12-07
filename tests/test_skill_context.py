"""Read-only skill routing/lookup and repository-authored skill metadata checks."""
import json
from pathlib import Path
import re
import unittest
import test_work_index
import test_prototype
import test_target
import test_component_build
import skill_context as s

ROOT=Path(__file__).resolve().parents[1]

class SkillMetadataTests(unittest.TestCase):
    def test_skill_manifest_and_references(self):
        cfg=json.loads((ROOT/"system.json").read_text())
        folder=ROOT/"skills/design-core"
        content=(folder/"SKILL.md").read_text()
        m=re.match(r"^---\nname: design-core\ndescription: ([^\n]+)\n---\n",content)
        self.assertIsNotNone(m)
        self.assertGreater(len(m[1]),50)
        self.assertLessEqual(len(m[1]),1024)
        self.assertIn("1.0.0",content)
        self.assertEqual(cfg["skill"]["version"],s.SKILL_VERSION)
        self.assertEqual(cfg["skill"]["path"],"skills/design-core/SKILL.md")
        self.assertLess(len(content.splitlines()),500)
        for path in ("bootstrap","components","prototype","target"):
            self.assertIn(f"references/{path}.md",content)
            self.assertTrue((folder/f"references/{path}.md").is_file())
        self.assertIn("$design-core",(folder/"agents/openai.yaml").read_text())
        self.assertFalse((folder/"README.md").exists())

    def test_doctor_reports_unreleased_and_pins(self):
        result=s.doctor(ROOT)
        self.assertEqual(result["skillVersion"],s.SKILL_VERSION)
        self.assertEqual(result["sourcePin"]["access"],"read-only")
        self.assertIn("skillReleasedVersion",result)
        self.assertFalse(result["sourceCheckoutVerified"])

    def test_lookup_does_not_claim_absence_of_unread_source(self):
        result=s.lookup(ROOT,"button",platform="android")
        self.assertFalse(result["sourceChecked"])
        self.assertIsNone(result["sourceMatches"])


class LookupTests(unittest.TestCase):
    def test_platform_filter_keeps_unimplemented_work_component(self):
        f=test_work_index.IndexTests();f.setUp();self.addCleanup(f.doCleanups);self.addCleanup(f.tearDown)
        base=f.record();f.implementation(base,platform="react")
        result=s.lookup(f.root,"demo","android")
        self.assertEqual(result["workMatches"],1)
        self.assertEqual(result["work"][0]["implementations"],{})
        self.assertIn("plan",result["reuseRequires"])

    def test_lookup_reads_pinned_git_source_not_head(self):
        f=test_component_build.SourceTests();f.setUp();self.addCleanup(f.doCleanups)
        result=s.lookup(f.root,"openai/demo","android",f.source)
        self.assertTrue(result["sourceChecked"])
        self.assertEqual(result["sourceMatches"],1)
        self.assertEqual(result["source"][0]["id"],"openai/demo")
        self.assertEqual(result["workMatches"],0)


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.f=test_prototype.PrototypeTests();self.f.setUp();self.addCleanup(self.f.doCleanups)

    def test_draft_and_approval_are_distinct(self):
        before=s.status(self.f.root)
        self.assertIn("continue-same-draft",before["prototype"]["availableActions"])
        self.assertNotIn("await-explicit-user-approval",before["prototype"]["availableActions"])
        self.f.populate();self.f.verify();self.f.commit("verified")
        verified=s.status(self.f.root)
        self.assertIn("await-explicit-user-approval",verified["prototype"]["availableActions"])
        self.assertNotIn("start-target-only-if-explicitly-requested",verified["prototype"]["availableActions"])
        s.p.approve(self.f.root,"User approved fixture")
        approved=s.status(self.f.root)
        self.assertTrue(approved["prototype"]["approvedSnapshot"]["valid"])
        self.assertIn("start-target-only-if-explicitly-requested",approved["prototype"]["availableActions"])
        self.assertEqual(approved["application"]["status"],"absent")

    def test_changed_evidence_not_ready(self):
        self.f.populate();self.f.verify()
        self.f.write("prototype/evidence/results.txt","changed")
        state=s.status(self.f.root)["prototype"]
        self.assertFalse(state["verification"]["valid"])
        self.assertNotIn("await-explicit-user-approval",state["availableActions"])


class TargetRouteTests(unittest.TestCase):
    def test_target_status_keeps_separate_gates(self):
        f=test_target.TargetTests();f.setUp();self.addCleanup(f.doCleanups)
        f.populate()
        start=s.status(f.root)["application"]
        self.assertEqual(start["phase"],"ui")
        self.assertNotIn("begin-integration-after-clean-commit",start["availableActions"])
        f.verify();f.commit("ui")
        verified=s.status(f.root)["application"]
        self.assertIn("begin-integration-after-clean-commit",verified["availableActions"])
        s.t.begin_integration(f.root)
        mid=s.status(f.root)["application"]
        self.assertIn("connect-real-functionality",mid["availableActions"])
        self.assertNotIn("await-explicit-user-approval",mid["availableActions"])
        f.connect();f.verify(True);f.commit("final")
        final=s.status(f.root)["application"]
        self.assertIn("await-explicit-user-approval",final["availableActions"])
        self.assertEqual(s.status(f.root)["prototype"]["status"],"approved")

if __name__=="__main__":unittest.main()
