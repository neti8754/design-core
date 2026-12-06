#!/usr/bin/env python3
"""Generate, validate and query actual Design Core work records."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

if __package__:
    from . import corrections
else:
    import corrections

ROOT = Path(__file__).resolve().parents[1]
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
HASH = re.compile(r"[0-9a-f]{64}")
STATES = {"draft", "validated", "deprecated"}

def need(condition, message):
    if not condition:
        raise ValueError(message)

def read_json(path):
    need(path.is_file() and not path.is_symlink(), f"Missing/unsafe JSON: {path}")
    return json.loads(path.read_text(encoding="utf-8"))

def version(value):
    need(isinstance(value, str) and VER.fullmatch(value), f"Invalid version: {value}")
    return value

def fingerprint(*dirs):
    """Deterministic hash of relative file paths and bytes."""
    h = hashlib.sha256()
    for folder in dirs:
        need(folder.is_dir() and not folder.is_symlink(), f"Missing/unsafe directory: {folder}")
        # Installed packages and generated outputs are not source inputs. The
        # tracked package manifests/lockfiles and build/test configs are inputs.
        ignored = {"__pycache__", ".git", "node_modules", "dist", "coverage", ".gradle", "build"}
        paths = []
        for path, dirs, files in os.walk(folder, followlinks=False):
            parent = Path(path)
            for name in list(dirs):
                if name in ignored:
                    dirs.remove(name)
                else:
                    need(not (parent / name).is_symlink(), f"Symlinks forbidden: {parent / name}")
            paths.extend(parent / name for name in files if not name.endswith(".pyc"))
        for p in sorted(paths):
            need(not p.is_symlink(), f"Symlinks forbidden: {p}")
            name = (folder.name + "/" + p.relative_to(folder).as_posix()).encode()
            b = p.read_bytes()
            h.update(len(name).to_bytes(8, "big") + name + len(b).to_bytes(8, "big") + b)
    return h.hexdigest()

def file_inside(base, relative, prefix=None):
    need(isinstance(relative, str) and relative and not relative.startswith("/") and "\\" not in relative and ".." not in Path(relative).parts, f"Invalid relative path: {relative}")
    need(not prefix or relative.startswith(prefix + "/"), f"Path must be under {prefix}/")
    p = base / relative
    need(p.resolve().is_relative_to(base.resolve()) and p.is_file() and not p.is_symlink(), f"Missing/unsafe file: {p}")
    return p

def load_source(path, pin):
    need(path is not None, "Source-derived records require --source-index from the pinned source commit")
    raw = path.read_bytes()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    need(blob == pin["indexBlobSha"], "Source index content does not match pinned Git blob")
    data = json.loads(raw)
    need(data["sourceSnapshot"]["sourceTreeSha"] == pin["sourceTreeSha"], "Source tree mismatch")
    entries = {e["id"]: e for e in data["entries"]}
    need(len(entries) == len(data["entries"]), "Duplicate source IDs")
    return entries

def generate(root=ROOT, source_index=None, *, lookup_only=False):
    system = read_json(root / "system.json")
    pin = system["source"]
    namespaces = set(system["layout"]["sourceNamespaces"])
    base = root / system["layout"]["components"]
    need(base.is_dir(), "Components directory missing")
    source_entries = None
    entries = []
    for group in sorted(base.iterdir()):
        if not group.is_dir():
            continue
        need(not group.is_symlink() and group.name in namespaces, f"Unknown namespace: {group.name}")
        for folder in sorted(group.iterdir()):
            if not folder.is_dir():
                continue
            need(not folder.is_symlink() and SLUG.fullmatch(folder.name), f"Invalid component folder: {folder}")
            identifier = f"{group.name}/{folder.name}"
            c = read_json(folder / "component.json")
            need(c["id"] == identifier, f"ID/path mismatch: {identifier}")
            for field in ("name", "purpose"):
                need(isinstance(c[field], str) and c[field].strip(), f"Missing {field}: {identifier}")
            need(isinstance(c["keywords"], list) and all(isinstance(k, str) for k in c["keywords"]), f"Invalid keywords: {identifier}")
            need(c["status"] in STATES, f"Invalid status: {identifier}")
            contract = c["contract"]
            file_inside(folder, contract["path"], "contract")
            contract_revision = fingerprint(folder / "contract")
            contract_version = version(contract["version"])
            source = c.get("source")
            if group.name == "design-core":
                need(source is None, "Original Design Core component must not claim upstream source")
            else:
                need(isinstance(source, dict) and source.get("id") == identifier and source.get("commit") == pin["commit"], f"Invalid pinned source: {identifier}")
                if not (lookup_only and source_index is None):
                    if source_entries is None:
                        source_entries = load_source(source_index, pin)
                    need(identifier in source_entries and source.get("specificationPath") == source_entries[identifier]["specificationPath"], f"Unknown source or specification mismatch: {identifier}")
                else:
                    need(isinstance(source.get("specificationPath"), str) and source["specificationPath"], "Missing source specification path")
            journal = corrections.journals(folder)
            general_plan = corrections.plan(journal)
            general_current = corrections.matching(contract.get("corrections"), general_plan)
            implementations = {}
            implbase = folder / "implementations"
            if implbase.exists():
                need(implbase.is_dir() and not implbase.is_symlink(), "Invalid implementations directory")
                for impl in sorted(implbase.iterdir()):
                    if not impl.is_dir():
                        continue
                    target = impl.name
                    need(not impl.is_symlink() and SLUG.fullmatch(target) and target not in {"contract", "general"}, f"Invalid platform: {target}")
                    if not (impl / "implementation.json").exists() and {p.name for p in impl.iterdir()} == {"corrections"}:
                        # A target may have requirements before its first implementation.
                        continue
                    m = read_json(impl / "implementation.json")
                    need(m["componentId"] == identifier and m["platform"] == target, f"Implementation identity mismatch: {impl}")
                    need(m["status"] in STATES, f"Invalid implementation status: {impl}")
                    file_inside(impl, m["entryPath"], "src")
                    revision = fingerprint(impl / "src", impl / "tests")
                    need(isinstance(m["contractRevision"], str) and HASH.fullmatch(m["contractRevision"]), "Invalid contract revision")
                    need(m["sourceCommit"] == (source["commit"] if source else None), f"Source commit mismatch: {impl}")
                    recorded_contract = version(m["contractVersion"])
                    reasons = []
                    if contract_revision != m["contractRevision"] or contract_version != recorded_contract:
                        reasons.append("contract-changed")
                    target_plan = corrections.plan(journal, target)
                    if c["status"] == "validated" and not general_current:
                        reasons.append("contract-corrections-changed")
                    if m["status"] == "validated" and not corrections.matching(m.get("corrections"), target_plan):
                        reasons.append("applicable-corrections-changed")
                    build_receipt_status = "missing"
                    if m["status"] == "validated":
                        v = m["verification"]
                        need(isinstance(v["revision"], str) and HASH.fullmatch(v["revision"]), "Invalid verification revision")
                        need(isinstance(v["command"], str) and v["command"].strip(), "Validated implementation requires test command")
                        need(isinstance(v["evidence"], list) and v["evidence"], "Validated implementation requires evidence")
                        for p in v["evidence"]:
                            file_inside(impl, p)
                        # A matching receipt is not sufficient: every applicable correction
                        # must have a corresponding test evidence path.
                        if corrections.matching(m.get("corrections"), target_plan):
                            evidence = v.get("correctionEvidence")
                            need(evidence is None or isinstance(evidence, dict), "Invalid correction evidence")
                            if evidence is None or set(evidence) != {e["id"] for e in target_plan["applied"]}:
                                reasons.append("correction-evidence-missing")
                            else:
                                for paths in evidence.values():
                                    need(isinstance(paths, list) and paths, "Correction evidence must be nonempty")
                                    for path in paths:
                                        need(path in v["evidence"], "Correction evidence must reference verification evidence")
                        if "buildReceiptSha256" in v:
                            receipt_hash = v["buildReceiptSha256"]
                            need(isinstance(receipt_hash, str) and HASH.fullmatch(receipt_hash), "Invalid build receipt hash")
                            receipt = impl / "evidence/build-verification.json"
                            if receipt.is_file() and not receipt.is_symlink() and hashlib.sha256(receipt.read_bytes()).hexdigest() == receipt_hash:
                                build_receipt_status = "hash-matches"
                            else:
                                build_receipt_status = "changed"
                                reasons.append("build-receipt-changed")
                        if v["revision"] != revision:
                            reasons.append("implementation-changed")
                    status = ("deprecated" if "deprecated" in (m["status"], c["status"]) else
                              "stale" if reasons else "draft" if "draft" in (m["status"], c["status"]) else
                              "validated")
                    implementations[target] = {
                        "path": (impl / "implementation.json").relative_to(root).as_posix(),
                        "version": version(m["version"]), "recordedStatus": m["status"],
                        "status": status, "reasons": reasons, "revision": revision,
                        "contractVersion": recorded_contract, "contractRevision": m["contractRevision"],
                        "entryPath": (impl / m["entryPath"]).relative_to(root).as_posix(),
                        "applicableCorrections": corrections.receipt(target_plan),
                        "recordedCorrections": m.get("corrections"),
                        "buildReceiptStatus": build_receipt_status,
                    }
            entries.append({
                "id": identifier, "name": c["name"], "purpose": c["purpose"], "keywords": c["keywords"],
                "origin": "design-core" if source is None else "source-derived", "source": source,
                "componentPath": (folder / "component.json").relative_to(root).as_posix(),
                "recordedStatus": c["status"], "status": "stale" if c["status"] == "validated" and not general_current else c["status"], "corrections": corrections.summary(journal), "contract": {"version": contract_version, "revision": contract_revision, "corrections": corrections.receipt(general_plan), "correctionsCurrent": general_current, "path": (folder / contract["path"]).relative_to(root).as_posix()},
                "generalCorrectionsPath": (folder / "corrections/general").relative_to(root).as_posix(),
                "implementations": implementations,
            })
    entries.sort(key=lambda e: e["id"])
    targets, states = {}, {}
    for e in entries:
        for target, m in e["implementations"].items():
            targets[target] = targets.get(target, 0) + 1
            states[m["status"]] = states.get(m["status"], 0) + 1
    return {
        "schemaVersion": "1.0.0", "designCoreArchitectureVersion": system["system"]["architectureVersion"],
        "status": "generated-work-inventory",
        "sourceSnapshot": {k: pin[k] for k in ("repository", "version", "tag", "commit", "sourceTreeSha", "indexPath", "indexBlobSha")},
        "correctionReconciliation": "active",
        "reuseGate": "tools/component_build.py plan",
        "counts": {"components": len(entries), "implementations": sum(targets.values()), "byPlatform": targets, "byImplementationStatus": states},
        "entries": entries,
    }

def rendered(data):
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"

def query(data, term, platform=None):
    term = term.casefold()
    result = []
    for e in data["entries"]:
        if platform and platform not in e["implementations"]:
            continue
        if any(term in s.casefold() for s in [e["id"], e["name"], e["purpose"], *e["keywords"]]):
            result.append(e)
    return sorted(result, key=lambda e: (e["id"].casefold() != term, e["id"]))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-index", type=Path, help="Pinned source index.json outside work repository")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    p = sub.add_parser("search")
    p.add_argument("query")
    p.add_argument("--platform")
    p = sub.add_parser("show")
    p.add_argument("id")
    p = sub.add_parser("fingerprint")
    p.add_argument("directories", type=Path, nargs="+")
    args = parser.parse_args()
    index = ROOT / "index.json"
    try:
        if args.command == "fingerprint":
            print(fingerprint(*args.directories))
        else:
            data = generate(ROOT, args.source_index)
            content = rendered(data)
            if args.command == "build":
                temporary = index.with_suffix(".json.tmp")
                temporary.write_text(content, encoding="utf-8")
                temporary.replace(index)
                print(f"Indexed {data['counts']['components']} components.")
            else:
                need(index.is_file() and index.read_text(encoding="utf-8") == content, "Work index stale; run build")
                if args.command == "check":
                    print("Work index is current.")
                elif args.command == "search":
                    print(rendered(query(data, args.query, args.platform)), end="")
                else:
                    result = [e for e in data["entries"] if e["id"] == args.id]
                    need(len(result) == 1, f"Component not present in work inventory: {args.id}")
                    print(rendered(result[0]), end="")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
