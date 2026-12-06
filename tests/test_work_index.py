import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("work_index", ROOT / "tools/work_index.py")
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sys = json.loads((ROOT / "system.json").read_text())
        self.write("system.json", self.sys)
        for ns in self.sys["layout"]["sourceNamespaces"]:
            (self.root / "components" / ns).mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data, encoding="utf-8")
        return p

    def record(self, ident="design-core/demo", status="draft", source=None):
        base = "components/" + ident
        self.write(base + "/component.json", {"id": ident, "name": "Demo", "purpose": "Example", "keywords": ["כפתור"], "status": status, "source": source, "contract": {"version": "1.0.0", "path": "contract/specification.json", "corrections": w.corrections.receipt(w.corrections.plan({"general": {"active": []}}))}})
        self.write(base + "/contract/specification.json", {"states": ["default", "disabled"]})
        return base

    def implementation(self, base, ident="design-core/demo", platform="react", status="draft", source_commit=None):
        folder = base + "/implementations/" + platform
        self.write(folder + "/src/entry.txt", "code")
        self.write(folder + "/tests/test.txt", "test")
        revision = w.fingerprint(self.root / folder / "src", self.root / folder / "tests")
        m = {"componentId": ident, "platform": platform, "version": "1.0.0", "status": status, "entryPath": "src/entry.txt", "contractVersion": "1.0.0", "contractRevision": w.fingerprint(self.root / base / "contract"), "sourceCommit": source_commit}
        if status == "validated":
            self.write(folder + "/evidence/result.txt", "fixture result")
            m["verification"] = {"revision": revision, "command": "fixture test", "evidence": ["evidence/result.txt"], "correctionEvidence": {}}
            m["corrections"] = w.corrections.receipt(w.corrections.plan(w.corrections.journals(self.root / base), platform))
        self.write(folder + "/implementation.json", m)
        return folder

    def test_fingerprint_prunes_generated_dependencies_but_hashes_lock(self):
        base = self.root / "inputs"
        self.write("inputs/package-lock.json", "lock")
        before = w.fingerprint(base)
        self.write("inputs/node_modules/pkg/file.js", "generated")
        self.assertEqual(before, w.fingerprint(base))
        self.write("inputs/package-lock.json", "changed")
        self.assertNotEqual(before, w.fingerprint(base))

    def test_lookup_only_defers_source_provenance_not_build(self):
        pin = self.sys["source"]
        self.record("mcpcn/real", source={"id":"mcpcn/real","commit":pin["commit"],"specificationPath":"specifications/mcpcn/real.json"})
        with self.assertRaises(ValueError):
            w.generate(self.root)
        self.assertEqual(w.generate(self.root, lookup_only=True)["counts"]["components"], 1)

    def test_empty(self):
        d = w.generate(self.root)
        self.assertEqual(d["counts"]["components"], 0)
        self.assertEqual(d["entries"], [])

    def test_real_records_and_search(self):
        base = self.record()
        self.implementation(base)
        self.implementation(base, platform="android")
        d = w.generate(self.root)
        self.assertEqual(d["counts"]["implementations"], 2)
        self.assertEqual(d["counts"]["byPlatform"], {"android": 1, "react": 1})
        self.assertEqual(w.query(d, "כפתור", "android")[0]["id"], "design-core/demo")
        self.assertEqual(w.query(d, "demo", "ios"), [])
        self.assertEqual(w.rendered(d), w.rendered(w.generate(self.root)))

    def test_contract_change(self):
        base = self.record(status="validated")
        self.implementation(base, status="validated")
        self.assertEqual(w.generate(self.root)["entries"][0]["implementations"]["react"]["status"], "validated")
        self.write(base + "/contract/specification.json", {"states": ["new"]})
        m = w.generate(self.root)["entries"][0]["implementations"]["react"]
        self.assertEqual(m["status"], "stale")
        self.assertIn("contract-changed", m["reasons"])

    def test_changed_implementation(self):
        base = self.record(status="validated")
        x = self.implementation(base, status="validated")
        self.write(x + "/src/entry.txt", "changed")
        m = w.generate(self.root)["entries"][0]["implementations"]["react"]
        self.assertEqual(m["status"], "stale")
        self.assertIn("implementation-changed", m["reasons"])

    def test_missing_evidence(self):
        base = self.record(status="validated")
        x = self.implementation(base, status="validated")
        (self.root / x / "evidence/result.txt").unlink()
        with self.assertRaises(ValueError):
            w.generate(self.root)

    def test_no_phantom_component(self):
        (self.root / "components/openai/button").mkdir()
        with self.assertRaises(ValueError):
            w.generate(self.root)

    def test_custom_cannot_claim_source(self):
        self.record(source={"id": "openai/button"})
        with self.assertRaises(ValueError):
            w.generate(self.root)

    def test_source_pin_and_tamper(self):
        ident = "openai/button"
        pin = self.sys["source"]
        p = self.write("source-index.json", {"sourceSnapshot": {"sourceTreeSha": pin["sourceTreeSha"]}, "entries": [{"id": ident, "specificationPath": "specifications/openai/button.json"}]})
        raw = p.read_bytes()
        pin["indexBlobSha"] = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        self.write("system.json", self.sys)
        self.record(ident, source={"id": ident, "commit": pin["commit"], "specificationPath": "specifications/openai/button.json"})
        with self.assertRaises(ValueError):
            w.generate(self.root)
        self.assertEqual(w.generate(self.root, p)["entries"][0]["origin"], "source-derived")
        p.write_bytes(raw + b" ")
        with self.assertRaisesRegex(ValueError, "pinned Git blob"):
            w.generate(self.root, p)

    def test_deprecated(self):
        base = self.record(status="deprecated")
        self.implementation(base)
        self.assertEqual(w.generate(self.root)["entries"][0]["implementations"]["react"]["status"], "deprecated")

if __name__ == "__main__":
    unittest.main()
