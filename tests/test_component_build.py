"""Temporary candidate and Git source fixtures; never add fake inventory records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import test_work_index

w = test_work_index.w
import component_build as b

class BuildTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_work_index.IndexTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.root = self.fixture.root
        self.id = "design-core/demo"
        self.base = self.fixture.record(status="validated")
        self.folder = self.root / self.base
        self.fixture.write(self.base + "/contract/specification.json", {
            "requiredChecks": [{"subject": "default", "expected": "renders"}, {"subject": "disabled", "expected": "does not activate"}]
        })

    def setup_candidate(self, target="react", status="draft"):
        path = self.fixture.implementation(self.base, platform=target, status=status)
        self.impl = self.root / path
        self.fixture.write(path + "/tests/run.py", "from pathlib import Path\nPath('evidence').mkdir(exist_ok=True)\nPath('evidence/results.txt').write_text('fixture checks passed')\n")
        return path

    def plan(self, target="react", **kwargs):
        return b.make_plan(self.root, self.id, target, **kwargs)

    def coverage(self, plan=None):
        plan = plan or self.plan()
        return self.fixture.write("coverage.json", {case["id"]: {"result": "passed", "evidence": ["evidence/results.txt"]} for case in plan["coverage"]})

    def verify(self, command=None, coverage=None):
        return b.verify(self.root, self.id, "react", None, coverage or self.coverage(),
                        command or [sys.executable, "tests/run.py"])

    def test_missing_target_builds(self):
        self.assertEqual(self.plan()["decision"], "build")
        self.assertEqual(len(self.plan()["coverage"]), 2)

    def test_full_verified_reuse(self):
        self.setup_candidate()
        self.assertEqual(self.plan()["decision"], "rebuild")
        self.assertEqual(self.verify()["coverageCases"], 2)
        self.assertEqual(self.plan()["decision"], "reuse")
        self.assertEqual(self.plan(force=True)["decision"], "rebuild")

    def test_unverified_no_reuse(self):
        self.setup_candidate(status="validated")
        self.assertEqual(self.plan()["decision"], "rebuild")

    def test_failed_test_leaves_metadata(self):
        self.setup_candidate()
        metadata = self.impl / "implementation.json"
        original = metadata.read_bytes()
        with self.assertRaisesRegex(ValueError, "Target tests failed"):
            self.verify(command=[sys.executable, "-c", "raise SystemExit(1)"])
        self.assertEqual(metadata.read_bytes(), original)
        self.assertFalse((self.impl / b.REPORT).exists())

    def test_missing_case_fails(self):
        self.setup_candidate()
        with self.assertRaisesRegex(ValueError, "every required case"):
            self.verify(coverage=self.fixture.write("coverage.json", {}))

    def test_contract_case_cannot_be_skipped(self):
        self.setup_candidate()
        p = self.coverage()
        rows = json.loads(p.read_text())
        next(iter(rows.values())).update(result="not-applicable", reason="fixture")
        p.write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, "Only source cases"):
            self.verify(coverage=p)

    def test_evidence_tamper_prevents_reuse(self):
        self.setup_candidate()
        self.verify()
        (self.impl / "evidence/results.txt").write_text("changed")
        self.assertEqual(self.plan()["decision"], "rebuild")

    def test_test_mutation_fails(self):
        self.setup_candidate()
        with self.assertRaisesRegex(ValueError, "Inputs changed"):
            self.verify(command=[sys.executable, "-c", "from pathlib import Path; Path('src/entry.txt').write_text('changed')"])

    def test_source_values_expand(self):
        spec = {"verification": {"requiredChecks": [{"kind": "property-values", "subject": "size", "values": ["small", "large"], "expected": "matches"}], "commonReview": ["check keyboard"]}}
        cases = b.coverage_cases(spec, None, {"requirements": []})
        self.assertEqual(len(cases), 3)
        self.assertEqual({r["requirement"].get("value") for r in cases}, {"small", "large", None})

    def test_catalog_expands_each_export(self):
        spec = {"verification": {"requiredChecks": [{"kind": "icon-catalog", "subject": "all", "expected": "geometry"}]},
                "iconCatalog": [{"name": "a", "file": "a.tsx"}, {"name": "b", "file": "b.tsx"}]}
        self.assertEqual(len(b.coverage_cases(spec, None, {"requirements": []})), 2)

    def test_receipt_tamper_marks_index_stale(self):
        self.setup_candidate()
        self.verify()
        (self.impl / b.REPORT).write_text("{}")
        self.assertEqual(self.plan()["decision"], "rebuild")
        self.assertIn("build-receipt-changed", w.generate(self.root)["entries"][0]["implementations"]["react"]["reasons"])

    def test_technical_correction_only_applies_target(self):
        self.setup_candidate()
        self.verify()
        event = {"id": "android/000001-fix", "action": "add", "reason": "fixture",
                 "kind": "technical", "problem": "issue", "expected": "fixed", "solution": "native",
                 "checks": ["fixed"], "failedAttempts": [], "appliesTo": ["android"], "scopeReason": "Android only"}
        b.c.append(self.folder, "android", "fix", event)
        self.assertEqual(self.plan()["decision"], "reuse")
        self.assertEqual(len(self.plan("android")["coverage"]), 3)

class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "source"
        self.source.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.write("sources/ui.tsx", "original fixture")
        self.git("add", ".")
        self.git("commit", "-qm", "source")
        self.tree = self.git("rev-parse", "HEAD:sources")
        self.id = "openai/demo"
        specpath = "specifications/openai/demo.json"
        self.write(specpath, {"id": self.id, "provenance": {"sourceTreeSha": self.tree},
                   "usage": {"sourceEntry": "sources/ui.tsx"},
                   "dependencies": {}, "sourceEvidence": [{"file": "sources/ui.tsx", "sha256": b.sha(b"original fixture")}],
                   "verification": {"requiredChecks": [{"kind": "example", "subject": "default", "expected": "fixture"}]}})
        self.write("index.json", {"sourceSnapshot": {"sourceTreeSha": self.tree}, "entries": [{"id": self.id, "specificationPath": specpath}]})
        self.git("add", ".")
        self.git("commit", "-qm", "pin")
        self.fixture = test_work_index.IndexTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.root = self.fixture.root
        self.pin = self.fixture.sys["source"]
        self.pin.update(commit=self.git("rev-parse", "HEAD"), sourceTreeSha=self.tree, indexBlobSha=self.git("rev-parse", "HEAD:index.json"))
        self.fixture.write("system.json", self.fixture.sys)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.source), *args]).decode().strip()

    def write(self, path, value):
        p = self.source / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value) if isinstance(value, dict) else value)

    def test_first_source_build_reads_pinned_not_worktree(self):
        self.write("sources/ui.tsx", "uncommitted modification")
        self.git("add", ".")
        self.git("commit", "-qm", "later")
        plan = b.make_plan(self.root, self.id, "android", self.source)
        self.assertEqual(plan["decision"], "build")
        self.assertEqual(plan["source"]["commit"], self.pin["commit"])
        self.assertEqual(plan["source"]["evidenceFiles"][0]["sha256"], b.sha(b"original fixture"))
        self.assertEqual(len(plan["coverage"]), 1)
        self.assertEqual(w.generate(self.root)["counts"]["components"], 0)

    def test_bad_pin_fails(self):
        self.pin["indexBlobSha"] = "0" * 40
        self.fixture.write("system.json", self.fixture.sys)
        with self.assertRaisesRegex(ValueError, "index blob mismatch"):
            b.make_plan(self.root, self.id, "react", self.source)

    def test_unknown_source_fails(self):
        with self.assertRaisesRegex(ValueError, "Unknown exact source"):
            b.make_plan(self.root, "openai/missing", "react", self.source)

if __name__ == "__main__":
    unittest.main()
