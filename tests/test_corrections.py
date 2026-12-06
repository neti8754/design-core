"""Integration fixtures are temporary and never registered in the real inventory."""
import json
from pathlib import Path
import tempfile
import unittest
import test_work_index
w = test_work_index.w

c = w.corrections


def event(scope="general", number=1, slug="fix", **changes):
    value = {
        "id": f"{scope}/{number:06d}-{slug}", "action": "add",
        "reason": "Reusable improvement", "kind": "design" if scope == "general" else "technical",
        "problem": "Fixture problem", "expected": "Fixture expectation",
        "solution": "Fixture solution", "checks": ["default", "disabled"],
        "failedAttempts": ["prior approach"], "appliesTo": "all" if scope == "general" else [scope],
    }
    if scope != "general":
        value["scopeReason"] = "Platform implementation detail"
    value.update(changes)
    return value


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, scope="general", number=1, slug="fix", **changes):
        return c.append(self.path, scope, slug, event(scope, number, slug, **changes))

    def test_target_selection(self):
        self.add()
        self.add("react")
        self.add("android")
        journal = c.journals(self.path)
        self.assertEqual([x["id"] for x in c.plan(journal, "react")["applied"]], ["general/000001-fix", "react/000001-fix"])
        self.assertEqual([x["id"] for x in c.plan(journal, "android")["applied"]], ["general/000001-fix", "android/000001-fix"])
        self.assertEqual([x["id"] for x in c.plan(journal, "php")["applied"]], ["general/000001-fix"])

    def test_replace_and_revoke(self):
        first = self.add()
        original = first.read_bytes()
        before = c.plan(c.journals(self.path))
        self.add(number=2, slug="improved", action="replace", target="general/000001-fix", expected="Better")
        mid = c.plan(c.journals(self.path))
        self.assertNotEqual(before["revision"], mid["revision"])
        c.append(self.path, "general", "cancel", {"id": "general/000003-cancel", "action": "revoke", "target": "general/000002-improved", "reason": "No longer appropriate"})
        journal = c.journals(self.path)
        self.assertEqual(len(journal["general"]["history"]), 3)
        self.assertEqual(c.plan(journal)["applied"], [])
        self.assertEqual(first.read_bytes(), original)

    def test_technical_not_general(self):
        with self.assertRaisesRegex(ValueError, "platform-specific"):
            self.add(kind="technical")

    def test_platform_cannot_leak(self):
        with self.assertRaisesRegex(ValueError, "cannot affect"):
            self.add("react", appliesTo=["react", "android"])

    def test_limited_general_requires_reason(self):
        with self.assertRaisesRegex(ValueError, "justification"):
            self.add(appliesTo=["react"])
        self.add(appliesTo=["react"], scopeReason="Keyboard-only behavior")
        j = c.journals(self.path)
        self.assertEqual(len(c.plan(j, "react")["applied"]), 1)
        self.assertEqual(c.plan(j, "android")["applied"], [])

    def test_cross_scope_and_inactive_replacement_rejected(self):
        self.add()
        with self.assertRaisesRegex(ValueError, "same scope"):
            self.add("react", action="replace", target="general/000001-fix")
        with self.assertRaisesRegex(ValueError, "same scope"):
            self.add(number=2, action="replace", target="general/000099-missing")

    def test_sequence_and_content_tamper(self):
        p = self.add()
        p.rename(p.with_name("000002-fix.json"))
        with self.assertRaisesRegex(ValueError, "sequential"):
            c.journals(self.path)

    def test_content_change_revision(self):
        p = self.add()
        before = c.plan(c.journals(self.path))
        x = json.loads(p.read_text())
        x["expected"] = "Changed"
        p.write_text(json.dumps(x))
        self.assertNotEqual(before["revision"], c.plan(c.journals(self.path))["revision"])

    def test_missing_checks_rejected(self):
        with self.assertRaisesRegex(ValueError, "acceptance checks"):
            self.add(checks=[])


class CorrectionIndexTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_work_index.IndexTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.root = self.fixture.root
        self.base = self.fixture.record(status="validated")
        self.folder = self.root / self.base
        for target in ("react", "android"):
            self.fixture.implementation(self.base, platform=target, status="validated")

    def entry(self):
        return w.generate(self.root)["entries"][0]

    def update_json(self, relative, update):
        p = self.folder / relative
        d = json.loads(p.read_text())
        update(d)
        p.write_text(json.dumps(d))

    def test_general_stales_both(self):
        c.append(self.folder, "general", "fix", event())
        e = self.entry()
        self.assertFalse(e["contract"]["correctionsCurrent"])
        self.assertEqual(e["status"], "stale")
        for m in e["implementations"].values():
            self.assertEqual(m["status"], "stale")
            self.assertIn("applicable-corrections-changed", m["reasons"])

    def test_technical_only_stales_own_platform(self):
        c.append(self.folder, "react", "fix", event("react"))
        m = self.entry()["implementations"]
        self.assertEqual(m["react"]["status"], "stale")
        self.assertEqual(m["android"]["status"], "validated")
        self.assertEqual(m["android"]["applicableCorrections"]["applied"], [])

    def test_receipt_and_evidence_needed(self):
        c.append(self.folder, "react", "fix", event("react"))
        p = c.plan(c.journals(self.folder), "react")
        self.update_json("implementations/react/implementation.json", lambda m: m.update(corrections=c.receipt(p)))
        m = self.entry()["implementations"]["react"]
        self.assertEqual(m["status"], "stale")
        self.assertIn("correction-evidence-missing", m["reasons"])
        self.update_json("implementations/react/implementation.json", lambda m: m["verification"].update(correctionEvidence={"react/000001-fix": ["evidence/result.txt"]}))
        self.assertEqual(self.entry()["implementations"]["react"]["status"], "validated")

    def test_general_receipt_cannot_skip_contract(self):
        c.append(self.folder, "general", "fix", event())
        p = c.plan(c.journals(self.folder), "react")
        self.update_json("implementations/react/implementation.json", lambda m: (m.update(corrections=c.receipt(p)), m["verification"].update(correctionEvidence={"general/000001-fix": ["evidence/result.txt"]})))
        self.assertIn("contract-corrections-changed", self.entry()["implementations"]["react"]["reasons"])
        self.update_json("component.json", lambda m: m["contract"].update(corrections=c.receipt(c.plan(c.journals(self.folder)))))
        self.assertEqual(self.entry()["implementations"]["react"]["status"], "validated")

    def test_correction_only_target_not_fake_implementation(self):
        c.append(self.folder, "php", "fix", event("php"))
        e = self.entry()
        self.assertNotIn("php", e["implementations"])
        self.assertEqual(e["corrections"]["php"]["active"], ["php/000001-fix"])

    def test_revoke_stales_previously_applied(self):
        c.append(self.folder, "react", "fix", event("react"))
        p = c.plan(c.journals(self.folder), "react")
        self.update_json("implementations/react/implementation.json", lambda m: (m.update(corrections=c.receipt(p)), m["verification"].update(correctionEvidence={"react/000001-fix": ["evidence/result.txt"]})))
        self.assertEqual(self.entry()["implementations"]["react"]["status"], "validated")
        c.append(self.folder, "react", "remove", {"id": "react/000002-remove", "action": "revoke", "target": "react/000001-fix", "reason": "Reverted"})
        self.assertEqual(self.entry()["implementations"]["react"]["status"], "stale")


if __name__ == "__main__":
    unittest.main()
