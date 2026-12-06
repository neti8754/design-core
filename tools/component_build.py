#!/usr/bin/env python3
"""Plan a component build from pinned originals and verify a target candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

if __package__:
    from . import corrections as c, work_index as w
else:
    import corrections as c
    import work_index as w

ROOT = Path(__file__).resolve().parents[1]
REPORT = "evidence/build-verification.json"
LOG = "evidence/build-test.log"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_source_path(path):
    w.need(isinstance(path, str) and path and not path.startswith("/") and "\\" not in path
           and all(part not in {"", ".", ".."} for part in path.split("/")), "Unsafe source path")
    return path


class PinnedSource:
    def __init__(self, checkout, pin, work_root):
        self.checkout = Path(checkout).resolve()
        self.pin = pin
        w.need(self.checkout.is_dir() and not self.checkout.is_relative_to(Path(work_root).resolve())
               and not Path(work_root).resolve().is_relative_to(self.checkout),
               "Use a separate read-only source checkout")
        self.commit = pin["commit"]
        w.need(self.git("rev-parse", "--verify", self.commit + "^{commit}").decode().strip() == self.commit,
               "Pinned source commit unavailable")
        w.need(self.git("rev-parse", self.commit + ":sources").decode().strip() == pin["sourceTreeSha"],
               "Pinned sources tree mismatch")
        w.need(self.git("rev-parse", self.commit + ":" + safe_source_path(pin["indexPath"])).decode().strip() == pin["indexBlobSha"],
               "Pinned source index blob mismatch")
        self.index_bytes = self.read(pin["indexPath"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.json"
            path.write_bytes(self.index_bytes)
            self.entries = w.load_source(path, pin)

    def git(self, *args):
        result = subprocess.run(["git", "--no-replace-objects", "-C", str(self.checkout), *args],
                                capture_output=True, check=False, timeout=60)
        w.need(result.returncode == 0, "Cannot read pinned Git data: " + result.stderr.decode(errors="replace"))
        return result.stdout

    def read(self, path):
        return self.git("show", self.commit + ":" + safe_source_path(path))

    def specification(self, identifier):
        w.need(identifier in self.entries, "Unknown exact source component: " + identifier)
        entry = self.entries[identifier]
        path = safe_source_path(entry["specificationPath"])
        raw = self.read(path)
        data = json.loads(raw)
        w.need(data["id"] == identifier and data["provenance"]["sourceTreeSha"] == self.pin["sourceTreeSha"],
               "Specification identity mismatch")
        files = data["sourceEvidence"]
        w.need(isinstance(files, list) and files, "Source evidence missing")
        for file in files:
            path_file = safe_source_path(file["file"])
            w.need(sha(self.read(path_file)) == file["sha256"], "Source evidence hash mismatch: " + path_file)
        return entry, data, sha(raw)


def coverage_cases(spec, contract, correction_plan):
    cases = {}
    def add(origin, requirement):
        key = origin + "/" + c.digest(requirement)
        cases[key] = {"id": key, "origin": origin, "requirement": requirement}
    if spec is not None:
        v = spec["verification"]
        for check in v["requiredChecks"]:
            if check.get("kind") == "property-values":
                w.need(isinstance(check.get("values"), list) and check["values"], "Missing property values")
                for value in check["values"]:
                    one = dict(check)
                    one.pop("values")
                    one["value"] = value
                    add("source", one)
            elif check.get("kind") == "icon-catalog":
                catalog = spec.get("iconCatalog")
                w.need(isinstance(catalog, list) and catalog, "Missing named icon catalog")
                for icon in catalog:
                    w.need(c.nonempty(icon.get("name")) and c.nonempty(icon.get("file")), "Invalid icon catalog entry")
                    add("source", {**check, "icon": icon})
            else:
                add("source", check)
        for section in ("specificReview", "commonReview"):
            for check in v.get(section, []):
                add("source", {"kind": section, "expected": check})
    if contract is not None:
        checks = contract.get("requiredChecks")
        w.need(isinstance(checks, list) and checks, "Work contract requires explicit requiredChecks")
        for check in checks:
            w.need(isinstance(check, dict) and c.nonempty(check.get("subject")) and c.nonempty(check.get("expected")),
                   "Each contract check needs subject and expected")
            add("contract", check)
    for correction in correction_plan["requirements"]:
        for check in correction["checks"]:
            add("correction", {"correctionId": correction["id"], "expected": check})
    w.need(bool(cases), "No explicit verification requirements")
    return list(cases.values())


def make_plan(root, identifier, platform, source_checkout=None, force=False):
    w.need(c.valid_platform(platform), "Invalid platform")
    system = w.read_json(root / "system.json")
    parts = identifier.split("/")
    w.need(len(parts) == 2 and parts[0] in system["layout"]["sourceNamespaces"] and w.SLUG.fullmatch(parts[1]),
           "Invalid component ID")
    folder = root / "components" / identifier
    source = None
    source_record, spec, spec_hash = None, None, None
    if parts[0] != "design-core":
        w.need(source_checkout is not None, "Source-derived builds need --source-checkout")
        source = PinnedSource(source_checkout, system["source"], root)
        entry, spec, spec_hash = source.specification(identifier)
        source_record = {"id": identifier, "repository": system["source"]["repository"],
                         "commit": source.commit, "specificationPath": entry["specificationPath"],
                         "specificationRevision": spec_hash, "sourceEntry": spec["usage"]["sourceEntry"],
                         "evidenceFiles": spec["sourceEvidence"], "dependencies": spec["dependencies"]}
    with tempfile.TemporaryDirectory() as tmp:
        index_path = None
        if source_checkout is not None:
            if source is None:
                source = PinnedSource(source_checkout, system["source"], root)
            index_path = Path(tmp) / "index.json"
            index_path.write_bytes(source.index_bytes)
        inventory = w.generate(root, index_path)
    existing = next((e for e in inventory["entries"] if e["id"] == identifier), None)
    w.need(existing is not None or spec is not None, "Register a new independent component and its contract before planning")
    w.need(existing is None or existing["status"] != "deprecated", "Component is deprecated")
    journal = c.journals(folder) if existing else {"general": {"active": [], "history": []}}
    general, target = c.plan(journal), c.plan(journal, platform)
    contract = w.read_json(root / existing["contract"]["path"]) if existing else None
    checks = coverage_cases(spec, contract, target)
    impl = existing["implementations"].get(platform) if existing else None
    w.need(impl is None or impl["status"] != "deprecated", "Target implementation is deprecated")
    inputs = {"componentId": identifier, "platform": platform, "sourceSpecificationRevision": spec_hash,
              "sourceCommit": source_record["commit"] if source_record else None,
              "contractRevision": existing["contract"]["revision"] if existing else None,
              "contractVersion": existing["contract"]["version"] if existing else None,
              "generalCorrections": c.receipt(general), "targetCorrections": c.receipt(target),
              "coverage": [x["id"] for x in checks]}
    result = {"componentId": identifier, "platform": platform, "source": source_record,
              "contract": existing["contract"] if existing else None,
              "generalCorrections": general, "targetCorrections": target,
              "coverage": checks, "inputRevision": c.digest(inputs),
              "paths": {"component": folder.relative_to(root).as_posix(),
                        "implementation": (folder / "implementations" / platform).relative_to(root).as_posix()},
              "implementation": impl, "decision": "build" if impl is None else "rebuild",
              "reasons": ["implementation-missing"] if impl is None else list(impl["reasons"])}
    if impl:
        if force:
            result["reasons"].append("new-request")
        elif impl["status"] == "validated":
            try:
                check_report(root, result)
                result["decision"] = "reuse"
            except (ValueError, KeyError, TypeError, OSError) as exc:
                result["reasons"].append("verification-receipt-invalid: " + str(exc))
        else:
            result["reasons"].append("implementation-" + impl["status"])
    return result


def evidence_path(folder, name):
    w.need(name not in {REPORT, LOG}, "Coverage must identify actual test evidence, not generated receipt/log")
    return w.file_inside(folder, name, "evidence")


def validate_coverage(folder, plan, coverage):
    w.need(isinstance(coverage, dict) and set(coverage) == {x["id"] for x in plan["coverage"]},
           "Coverage must account for every required case, without unknown IDs")
    correction_ids = {x["id"] for x in plan["targetCorrections"]["applied"]}
    files = {}
    correction_evidence = {key: set() for key in correction_ids}
    for case in plan["coverage"]:
        row = coverage[case["id"]]
        w.need(isinstance(row, dict) and row.get("result") in ("passed", "not-applicable", "superseded"),
               "Case failed or unreviewed: " + case["id"])
        if row["result"] != "passed":
            w.need(case["origin"] == "source" and c.nonempty(row.get("reason")),
                   "Only source cases can have an explicitly justified exception")
            if row["result"] == "superseded":
                w.need(row.get("correctionId") in correction_ids, "Superseded case must identify an active applicable correction")
        paths = row.get("evidence")
        w.need(isinstance(paths, list) and bool(paths), "Each case needs actual evidence paths")
        for path in paths:
            files[path] = sha(evidence_path(folder, path).read_bytes())
            if case["origin"] == "correction":
                correction_evidence[case["requirement"]["correctionId"]].add(path)
    return files, {key: sorted(value) for key, value in correction_evidence.items()}


def check_report(root, plan):
    folder = root / plan["paths"]["implementation"]
    report = w.read_json(folder / REPORT)
    m = w.read_json(folder / "implementation.json")
    w.need(report["inputRevision"] == plan["inputRevision"] and report["implementationVersion"] == m["version"],
           "Build inputs or version changed")
    w.need(report["implementationRevision"] == w.fingerprint(folder / "src", folder / "tests"), "Code or tests changed")
    w.need(report["exitCode"] == 0 and isinstance(report["command"], list) and report["command"] and all(c.nonempty(x) for x in report["command"]), "No successful test run")
    files, mapped = validate_coverage(folder, plan, report["coverage"])
    w.need(files == report["evidenceHashes"] and sha(w.file_inside(folder, LOG).read_bytes()) == report["logHash"],
           "Verification evidence changed")
    v = m["verification"]
    w.need(v.get("buildReceiptSha256") == sha((folder / REPORT).read_bytes())
           and v["revision"] == report["implementationRevision"]
           and v["correctionEvidence"] == mapped and set(v["evidence"]) == set(files) | {REPORT, LOG}
           and v["command"] == shlex.join(report["command"]), "Verification metadata does not match build receipt")


def atomic_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(w.rendered(data))
        temporary = Path(f.name)
    temporary.replace(path)


def verify(root, identifier, platform, source_checkout, coverage_path, command, timeout=600):
    w.need(command and all(c.nonempty(x) for x in command), "Explicit test argv required")
    w.need(isinstance(timeout, int) and 0 < timeout <= 3600, "Timeout must be 1–3600 seconds")
    plan = make_plan(root, identifier, platform, source_checkout, force=True)
    w.need(plan["implementation"] is not None and plan["contract"] is not None and plan["contract"]["correctionsCurrent"],
           "Registered implementation and current reviewed contract required")
    folder = root / plan["paths"]["implementation"]
    metadata = folder / "implementation.json"
    m = w.read_json(metadata)
    component = w.read_json(root / plan["paths"]["component"] / "component.json")
    w.need(component["status"] == "validated", "Review and validate contract before verification")
    w.need(m["contractVersion"] == plan["contract"]["version"] and m["contractRevision"] == plan["contract"]["revision"],
           "Candidate must declare current contract version and fingerprint")
    revision = w.fingerprint(folder / "src", folder / "tests")
    raw_metadata = metadata.read_bytes()
    # Run explicitly authorized candidate tests; no shell interpolation or source writes.
    result = subprocess.run(command, cwd=folder, capture_output=True, timeout=timeout, check=False)
    log = result.stdout + b"\n--- stderr ---\n" + result.stderr
    w.need(result.returncode == 0, "Target tests failed (exit " + str(result.returncode) + "):\n" + log[-4000:].decode(errors="replace"))
    after = make_plan(root, identifier, platform, source_checkout, force=True)
    w.need(after["inputRevision"] == plan["inputRevision"] and metadata.read_bytes() == raw_metadata
           and w.fingerprint(folder / "src", folder / "tests") == revision, "Inputs changed during test execution")
    coverage = w.read_json(coverage_path)
    files, mapped = validate_coverage(folder, plan, coverage)
    report = {"inputRevision": plan["inputRevision"], "implementationRevision": revision,
              "implementationVersion": m["version"], "command": command, "exitCode": result.returncode,
              "coverage": coverage, "evidenceHashes": files, "logHash": sha(log)}
    evidence_dir = folder / "evidence"
    w.need(not evidence_dir.is_symlink() and not (folder / REPORT).is_symlink() and not (folder / LOG).is_symlink(),
           "Unsafe verification output path")
    evidence_dir.mkdir(exist_ok=True)
    (folder / LOG).write_bytes(log)
    atomic_json(folder / REPORT, report)
    m["corrections"] = c.receipt(plan["targetCorrections"])
    m["verification"] = {"revision": revision, "command": shlex.join(command), "evidence": sorted(set(files) | {REPORT, LOG}),
                         "correctionEvidence": mapped, "buildReceiptSha256": sha((folder / REPORT).read_bytes())}
    m["status"] = "validated"
    atomic_json(metadata, m)
    check_report(root, plan)
    # Regenerate through work_index explicitly before committing.
    return {"status": "verified", "coverageCases": len(coverage), "receipt": (folder / REPORT).relative_to(root).as_posix()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-checkout", type=Path)
    subs = parser.add_subparsers(dest="command", required=True)
    p = subs.add_parser("plan")
    p.add_argument("component")
    p.add_argument("platform")
    p.add_argument("--force", action="store_true", help="A new change requires rebuilding")
    p = subs.add_parser("verify")
    p.add_argument("component")
    p.add_argument("platform")
    p.add_argument("--coverage", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--test-command", nargs=argparse.REMAINDER, required=True)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            result = make_plan(ROOT, args.component, args.platform, args.source_checkout, args.force)
        else:
            result = verify(ROOT, args.component, args.platform, args.source_checkout, args.coverage.resolve(), args.test_command, args.timeout)
        print(w.rendered(result), end="")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
