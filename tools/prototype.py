#!/usr/bin/env python3
"""Manage prototype versions, declared connections, verification and Git snapshots in a project."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tarfile

if __package__:
    from . import prototype_components as components, version, work_index as w
else:
    import prototype_components as components
    import version
    import work_index as w

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "prototype/manifest.json"
CONNECTIONS = "prototype/connections.json"
BINDINGS = "prototype/simulation/bindings.json"
RECEIPT = "prototype/evidence/verification.json"
LOG = "prototype/evidence/test.log"
SHA = re.compile(r"[0-9a-f]{40}")
HASH = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*")
TAG = re.compile(r"prototype/v(\d+\.\d+\.\d+)")
BRANCH = re.compile(r"prototype/work/v(\d+\.\d+\.\d+)")
MARKER = re.compile(r"@dc-binding\s+([a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*)")
GLOBAL = ["clean-mode", "simulation-toggle-clear-reset", "navigation-and-flows",
          "responsive-rtl-accessibility", "connection-inventory-review", "pinned-dependencies"]


def need(condition, message):
    w.need(condition, message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def strings(value, required=False):
    return isinstance(value, list) and (bool(value) or not required) and all(text(x) for x in value) and len(set(value)) == len(value)


def argv(value):
    return isinstance(value, list) and bool(value) and all(text(x) for x in value)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canon(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def git(root, *args, check=True):
    result = subprocess.run(["git", "--no-replace-objects", "-C", str(root), *args],
                            capture_output=True, timeout=90, check=False)
    if check:
        need(result.returncode == 0, "Git: " + result.stderr.decode(errors="replace").strip())
    return result.stdout.decode().strip() if check else result


def project(path):
    root = Path(path).resolve()
    need(root.is_dir() and Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root,
         "Use the root of a Git project checkout")
    need(not root.is_relative_to(ROOT) and not ROOT.is_relative_to(root),
         "Prototype snapshots belong in the user's project, not Design Core")
    # Never write to the locked source (including a renamed checkout).
    if (root / "sources.json").is_file() and (root / "sources").is_dir() and (root / "specifications").is_dir():
        raise ValueError("Design Core Source is read-only")
    if (root / "system.json").is_file():
        try:
            repository = w.read_json(root / "system.json").get("system", {}).get("repository")
        except (ValueError, TypeError):
            repository = None
        need(repository != "neti8754/design-core", "Use a separate project, not Design Core")
    for p in [root / "prototype", root / MANIFEST, root / CONNECTIONS, root / "prototype/simulation",
              root / "prototype/evidence", root / BINDINGS, root / RECEIPT, root / LOG, root / components.USAGE]:
        need(not p.is_symlink(), f"Unsafe project path: {p}")
    return root


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as fp:
        fp.write(w.rendered(data))
        tmp = Path(fp.name)
    tmp.replace(path)


def sha_ok(value):
    return isinstance(value, str) and SHA.fullmatch(value)


def version_ok(value):
    version.parse(value)
    return value


def pin_config():
    system = w.read_json(ROOT / "system.json")
    return system["source"], w.read_json(ROOT / "simulation/package.json")["version"]


def tag(v):
    return version.tag_name("prototype", v)


def manifest(root):
    return w.read_json(root / MANIFEST)


def init(root, name, design_commit, simulation_commit=None):
    need(text(name) and sha_ok(design_commit) and (simulation_commit is None or sha_ok(simulation_commit)), "Project name and exact Design Core commit required")
    need(not (root / "prototype").exists(), "Prototype directory already exists; refusing overwrite")
    source, simulation_version = pin_config()
    data = {"schemaVersion": "1.0.0", "project": name, "version": "1.0.0", "status": "draft",
            "base": None, "change": "initial", "approval": None,
            "dependencies": {"source": {k:source[k] for k in ("repository", "version", "commit", "sourceTreeSha")},
                             "designCore": {"repository": "neti8754/design-core", "architectureVersion": "1.0.0", "commit": design_commit},
                             "simulation": {"version": simulation_version, "commit": simulation_commit or design_commit},
                             "components": []},
            "entryPath": None, "screens": [], "flows": []}
    (root / "prototype").mkdir()
    atomic(root / MANIFEST, data)
    atomic(root / CONNECTIONS, {"schemaVersion": "1.0.0", "entries": [], "noConnectionsReason": None})
    atomic(root / BINDINGS, [])
    atomic(root / components.USAGE, components.initial())
    for directory in ("src", "mock", "tests", "evidence"):
        p = root / "prototype" / directory
        p.mkdir()
        (p / ".gitkeep").touch()
    (root / "prototype/.gitignore").write_text("node_modules/\ndist/\ncoverage/\n.env*\n!.env.example\n", encoding="utf-8")
    return data


def local_file(root, path, prefixes=None):
    need(isinstance(path, str) and path.startswith("prototype/"), "Expected project-relative prototype path")
    if prefixes:
        need(any(path.startswith(p + "/") for p in prefixes), "Path outside allowed prototype location: " + path)
    return w.file_inside(root, path, "prototype")


def validate_pin(data):
    d = data["dependencies"]
    src, _ = pin_config()
    need(d["source"] == {k:src[k] for k in ("repository", "version", "commit", "sourceTreeSha")}, "Wrong locked source identity")
    need(d["designCore"]["repository"] == "neti8754/design-core" and d["designCore"]["architectureVersion"] == "1.0.0" and sha_ok(d["designCore"]["commit"]), "Design Core commit must be pinned")
    version_ok(d["simulation"]["version"])
    need(sha_ok(d["simulation"]["commit"]), "Simulation commit must be pinned")
    seen = set()
    for item in d["components"]:
        ident = item["id"]
        need(isinstance(ident, str) and re.fullmatch(r"(openai|ainativekit|mcpcn|design-core)/[a-z0-9]+(?:-[a-z0-9]+)*", ident) and ident not in seen, "Invalid or duplicate component dependency")
        seen.add(ident)
        version_ok(item["contractVersion"]); version_ok(item["implementationVersion"])
        need(item["platform"] == "react" and sha_ok(item["commit"]), "Prototype components must pin a React implementation commit")
        need((item["sourceCommit"] == src["commit"] if not ident.startswith("design-core/") else item["sourceCommit"] is None), "Wrong component source commit")
        receipt = item["corrections"]
        need(isinstance(receipt["revision"], str) and HASH.fullmatch(receipt["revision"]) and isinstance(receipt["applied"], list), "Missing pinned component corrections")
        ids = set()
        for row in receipt["applied"]:
            need(text(row["id"]) and row["id"] not in ids and isinstance(row["revision"], str) and HASH.fullmatch(row["revision"]), "Invalid correction receipt entry")
            ids.add(row["id"])
        need(digest(canon(receipt["applied"])) == receipt["revision"], "Correction receipt hash mismatch")


def named_rows(rows, kind):
    need(isinstance(rows, list), f"{kind} must be an array")
    result = {}
    for row in rows:
        key = row["id"]
        need(isinstance(key, str) and ID.fullmatch(key) and key not in {"constructor", "prototype", "__proto__"} and key not in result, f"Invalid/duplicate {kind} ID: {key}")
        result[key] = row
    return result


def check_bindings(root, ready):
    data = w.read_json(root / CONNECTIONS)
    need(data["schemaVersion"] == "1.0.0", "Wrong connection schema")
    entries = named_rows(data["entries"], "connection")
    bindings = named_rows(w.read_json(root / BINDINGS), "mock binding")
    need(not ready or entries or text(data.get("noConnectionsReason")), "Declare all connections or explain why none exist")
    used = set()
    for key, entry in entries.items():
        kind = entry["kind"]
        mock, target = entry["prototypeBehavior"], entry["targetBehavior"]
        need(kind in {"button", "data", "action", "connection", "permission"}, "Unknown binding kind")
        need(mock in {"mock", "local", "unconnected"} and target in {"real", "local", "omit"}, "Invalid binding behavior")
        for field in ("description", "trigger", "expected"):
            need(text(entry[field]), f"Missing {field}: {key}")
        need(strings(entry["states"], True) and strings(entry["errors"]), f"Declare states/errors: {key}")
        need((target != "real" and entry.get("realTarget") is None) or (target == "real" and text(entry.get("realTarget"))), f"Invalid realTarget: {key}")
        need(target != "omit" or text(entry.get("omitReason")), f"Omitted binding needs reason: {key}")
        refs = entry["codeRefs"]
        need(strings(refs, True), f"Missing code refs: {key}")
        for ref in refs:
            file = local_file(root, ref, ["prototype/src", "prototype/mock", "prototype/simulation"])
            need(key in MARKER.findall(file.read_text(encoding="utf-8")), f"Missing @dc-binding marker for {key} in {ref}")
        if kind == "button":
            invokes = entry.get("invokes")
            need(strings(invokes, True) and all(x in entries and entries[x]["kind"] == "action" for x in invokes), f"Button must reference declared actions: {key}")
            mock_modes = {entries[x]["prototypeBehavior"] for x in invokes}
            expected_mock = "mock" if "mock" in mock_modes else "local" if "local" in mock_modes else "unconnected"
            need(mock == expected_mock, f"Button prototype behavior does not match its actions: {key}")
            modes = {entries[x]["targetBehavior"] for x in invokes}
            expected_target = "real" if "real" in modes else "local" if "local" in modes else "omit"
            need(target == expected_target, f"Button target does not match its actions: {key}")
            need(entry.get("bindingId") is None, "Buttons link to actions, not direct mock bindings")
        elif mock == "mock":
            bind = entry.get("bindingId")
            need(bind in bindings and bindings[bind]["kind"] == kind, f"Missing/mismatched simulation binding: {key}")
            need(target == "real" or target == "omit", "Mock data/actions cannot silently become local production behavior")
            need(target != "real" or bindings[bind]["realTarget"] == entry["realTarget"], f"Mock real target mismatch: {key}")
            used.add(bind)
        else:
            need(entry.get("bindingId") is None, "Only mock entries may reference simulation bindings")
    for key, row in bindings.items():
        need(row["kind"] in {"data", "action", "permission", "connection"}, "Unknown simulation binding")
        need(all(text(row.get(x)) for x in ("description", "realTarget", "cleanBehavior")), "Incomplete simulation binding: " + key)
    need(used == set(bindings), "Some simulation bindings are not documented in connections")
    if ready:
        for directory in ("src", "mock", "simulation"):
            for p in (root / "prototype" / directory).rglob("*"):
                need(not p.is_symlink(), "Unsafe prototype file: " + str(p))
                if p.is_file() and p.suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".html"}:
                    for key in MARKER.findall(p.read_text(encoding="utf-8")):
                        need(key in entries and p.relative_to(root).as_posix() in entries[key]["codeRefs"], "Undocumented code binding: " + key)
    return entries


def validate(root, ready=False):
    data = manifest(root)
    version_ok(data["version"])
    need(data["schemaVersion"] == "1.0.0" and text(data["project"]) and data["status"] in {"draft", "approved"}, "Invalid prototype manifest")
    need(data["change"] in {"initial", "major", "minor", "patch"}, "Invalid change type")
    need((data["status"] == "draft" and data["approval"] is None) or (data["status"] == "approved" and text(data["approval"])), "Approval state mismatch")
    if data["base"] is None:
        need(data["version"] == "1.0.0" and data["change"] == "initial", "Only initial draft has no base")
    else:
        version_ok(data["base"]["version"])
        need(data["change"] != "initial" and version.parse(data["version"]) > version.parse(data["base"]["version"]) and sha_ok(data["base"]["commit"]), "Invalid base snapshot")
    validate_pin(data)
    entries = check_bindings(root, ready)
    screens = named_rows(data["screens"], "screen")
    flows = named_rows(data["flows"], "flow")
    for key, row in screens.items():
        need(text(row["name"]) and strings(row["states"], True) and strings(row["codeRefs"], True), f"Incomplete screen: {key}")
        for ref in row["codeRefs"]:
            local_file(root, ref, ["prototype/src"])
    for key, row in flows.items():
        need(text(row["name"]) and text(row["expected"]) and strings(row["steps"], True), f"Incomplete flow: {key}")
    if ready:
        need(screens, "At least one actual prototype screen required")
        local_file(root, data["entryPath"], ["prototype/src"])
        pkg = w.read_json(root / "prototype/package.json")
        need({"react", "react-dom"} <= set(pkg.get("dependencies", {})) and text(pkg.get("scripts", {}).get("test")) and any(text(pkg.get("scripts", {}).get(x)) for x in ("dev","start")), "React, browser launch and test commands must be declared in the prototype package")
        need(any((root / "prototype" / x).is_file() for x in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock")), "Pin package dependencies with a lockfile")
        need(any(p.is_file() and p.name != ".gitkeep" for p in (root / "prototype/tests").rglob("*")), "Actual prototype tests required")
    return data, entries, screens, flows


def checklist(root, historical=False):
    data, entries, screens, flows = validate(root, True)
    result = {}
    def add(key, expected):
        result[key] = expected
    for key in GLOBAL:
        add("review/" + key, key)
    for key, row in screens.items():
        for state in row["states"]:
            add("screen/" + key + "/" + digest(state.encode()), state)
    for key, row in flows.items():
        add("flow/" + key, row["expected"])
    if not (historical and data["status"] == "approved" and not (root / components.USAGE).exists()):
        result.update(components.audit(root, data, ROOT))
        add("review/component-style-parity", "Review all reusable visible roles against the locked design in browser states, including layout-sensitive, RTL and responsive variants.")
    for key, row in entries.items():
        add("connection/" + key, row["expected"])
        for kind in ("states", "errors"):
            for item in row[kind]:
                add("connection/" + key + "/" + kind + "/" + digest(item.encode()), item)
    return result


def tracked_inputs(root, include_evidence=False):
    base = root / "prototype"
    ignored = {"node_modules", "dist", "coverage", "__pycache__", ".git"}
    for directory, dirs, files in os.walk(base, followlinks=False):
        folder = Path(directory)
        for name in list(dirs):
            path = folder / name
            if name in ignored or (not include_evidence and path == base / "evidence"):
                dirs.remove(name)
            else:
                need(not path.is_symlink(), "Symlinks forbidden in prototype: " + str(path))
        for name in sorted(files):
            p = folder / name
            need(not p.is_symlink(), "Symlinks forbidden in prototype: " + str(p))
            need(not (name.startswith(".env") and name != ".env.example"), "Do not store secrets in prototype")
            yield p


def fingerprint(root):
    """Bind receipt to prototype inputs, excluding generated outputs and approval metadata."""
    base = root / "prototype"
    h = hashlib.sha256()
    for p in sorted(tracked_inputs(root)):
        rel = p.relative_to(base).as_posix()
        raw = p.read_bytes()
        if rel == "manifest.json":
            data = json.loads(raw); data["status"] = "draft"; data["approval"] = None; raw = canon(data)
        name = rel.encode()
        h.update(len(name).to_bytes(8,"big") + name + len(raw).to_bytes(8,"big") + raw)
    return h.hexdigest()


def require_tracked(root):
    output = git(root,"ls-files","-z","--","prototype")
    tracked = set(output.split("\0"))
    for p in tracked_inputs(root, include_evidence=True):
        need(p.relative_to(root).as_posix() in tracked, "Prototype input/evidence is not tracked: " + str(p))


def evidence(root, checks, coverage):
    need(isinstance(coverage, dict) and set(coverage) == set(checks), "Cover every required prototype check exactly")
    files = {}
    for key, row in coverage.items():
        need(row.get("result") == "passed" and strings(row.get("evidence"), True), "Missing or failed check: " + key)
        for ref in row["evidence"]:
            need(ref not in {RECEIPT, LOG}, "Coverage must reference actual case evidence")
            files[ref] = digest(local_file(root, ref, ["prototype/evidence"]).read_bytes())
    return files


def verify(root, coverage_path, command, timeout=600):
    data = manifest(root)
    need(data["status"] == "draft", "Approved prototype cannot be changed; start a new draft")
    need(argv(command) and isinstance(timeout,int) and 0 < timeout <= 3600, "Explicit test argv and valid timeout required")
    checks = checklist(root)
    inputs = fingerprint(root)
    run = subprocess.run(command, cwd=root / "prototype", capture_output=True, timeout=timeout, check=False)
    log = run.stdout + b"\n--- stderr ---\n" + run.stderr
    need(run.returncode == 0, "Prototype tests failed: " + log[-4000:].decode(errors="replace"))
    need(fingerprint(root) == inputs and checklist(root) == checks, "Prototype inputs changed during tests")
    coverage = w.read_json(coverage_path)
    hashes = evidence(root, checks, coverage)
    (root / LOG).write_bytes(log)
    receipt = {"version":data["version"], "inputRevision":inputs, "command":command, "exitCode":0,
               "coverage":coverage, "evidenceHashes":hashes, "logHash":digest(log)}
    atomic(root / RECEIPT, receipt)
    return {"status":"verified", "version":data["version"], "checks":len(checks)}


def check_receipt(root, historical=False):
    checks = checklist(root, historical=historical)
    data = manifest(root)
    r = w.read_json(root / RECEIPT)
    need(r["version"] == data["version"] and r["inputRevision"] == fingerprint(root) and r["exitCode"] == 0 and argv(r["command"]), "Prototype verification is stale")
    need(r["evidenceHashes"] == evidence(root, checks, r["coverage"]) and r["logHash"] == digest(local_file(root, LOG).read_bytes()), "Prototype evidence changed")
    return r


def clean(root):
    need(not git(root,"status","--porcelain","--untracked-files=all"), "Commit all project changes first; refusing to include unrelated work")


def validate_snapshot(root, sha):
    # Verify the committed snapshot, not the current worktree or a mutable branch.
    archive = git(root, "archive", "--format=tar", sha, "prototype", check=False)
    need(archive.returncode == 0, "Unable to read tagged snapshot")
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary).resolve()
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            for item in tar.getmembers():
                dest = (path / item.name).resolve()
                need(dest.is_relative_to(path) and (item.isfile() or item.isdir()), "Unsafe tagged prototype archive")
            tar.extractall(path, filter="data")
        check_receipt(path, historical=True)
        return manifest(path)


def resolve_approved(root, v):
    name = tag(v)
    need(git(root,"cat-file","-t","refs/tags/"+name) == "tag", "Expected annotated prototype tag")
    sha = git(root,"rev-parse","refs/tags/"+name+"^{commit}")
    m = validate_snapshot(root,sha)
    need(m["status"] == "approved" and m["version"] == v and text(m["approval"]), "Tag is not an approved prototype")
    return sha, m


def tags(root):
    items = []
    for name in git(root,"tag","--list","prototype/v*").splitlines():
        match = TAG.fullmatch(name)
        need(match is not None, "Invalid prototype tag: "+name)
        v = match[1]
        commit, data = resolve_approved(root,v)
        items.append({"version":v,"tag":name,"commit":commit,"base":data["base"],"approval":data["approval"]})
    return sorted(items, key=lambda x: version.parse(x["version"]))


def approve(root, confirmation):
    need(text(confirmation), "Explicit user approval text required")
    clean(root)
    data, *_ = validate(root, True)
    name = tag(data["version"])
    existing = git(root,"show-ref","--verify","--quiet","refs/tags/"+name,check=False)
    if existing.returncode == 0:
        commit, approved = resolve_approved(root,data["version"])
        need(data["status"] == "approved" and data == approved and not git(root,"diff",commit,"--","prototype"), "Tag already exists for another snapshot; cannot overwrite")
        return {"version":data["version"],"tag":name,"commit":commit,"status":"approved"}
    need(existing.returncode in {1, 128}, "Unable to check tag")
    check_receipt(root)
    require_tracked(root)
    if data["base"] is not None:
        base, _ = resolve_approved(root, data["base"]["version"])
        need(base == data["base"]["commit"] and git(root,"merge-base","--is-ancestor",base,"HEAD",check=False).returncode == 0, "Draft base does not match approved ancestor")
    # Recovery: if commit succeeded but tag creation failed, the same explicit approval can retry.
    if data["status"] == "draft":
        before = (root / MANIFEST).read_bytes()
        head_before = git(root,"rev-parse","HEAD")
        data["status"]="approved"; data["approval"]=confirmation
        atomic(root / MANIFEST,data)
        try:
            git(root,"commit","--only","-m","Approve prototype v"+data["version"],"--",MANIFEST)
        except ValueError:
            if git(root,"rev-parse","HEAD") == head_before:
                (root / MANIFEST).write_bytes(before)
            raise
    else:
        need(data["approval"] == confirmation, "Approval recovery must use the original confirmation")
    commit=git(root,"rev-parse","HEAD")
    need(validate_snapshot(root,commit) == data, "Committed approval snapshot mismatch")
    git(root,"tag","-a",name,commit,"-m","Approved prototype v"+data["version"])
    return {"version":data["version"],"tag":name,"commit":commit,"status":"approved"}


def next_draft(root, change, from_version=None, worktree=None):
    clean(root)
    current=manifest(root)
    need(current["status"] == "approved", "Finish/approve this draft before opening another version")
    committed,_=resolve_approved(root,current["version"])
    need(not git(root,"diff",committed,"--","prototype"), "Current prototype is not identical to its approved tag")
    base=from_version or current["version"]
    sha,data=resolve_approved(root,base)
    need(base == current["version"] or (worktree is not None and change == "major"), "Older-base alternatives require a new worktree and major version")
    known=[version.parse(item["version"]) for item in tags(root)]
    need(version.parse(base) == max(known) or (worktree is not None and change == "major"), "An older approved base requires a major alternative in a new worktree")
    for name in git(root,"for-each-ref","--format=%(refname:short)","refs/heads/prototype/work/").splitlines():
        match=BRANCH.fullmatch(name)
        need(match is not None,"Invalid prototype work branch")
        known.append(version.parse(match[1]))
    latest=".".join(map(str,max(known)))
    new=version.next_version(latest,change)
    branch="prototype/work/v"+new
    if worktree is not None:
        dest=Path(worktree).resolve()
        need(not dest.exists() and not dest.is_relative_to(root), "Use a new external worktree path")
        git(root,"worktree","add","-b",branch,str(dest),sha)
    else:
        need(base==current["version"],"Use a separate worktree for an older version")
        dest=root
        git(root,"switch","-c",branch)
    # No code or fixture files are overwritten; prior approved receipt is version-bound.
    data.update(version=new,status="draft",base={"version":base,"commit":sha},change=change,approval=None)
    atomic(dest / MANIFEST,data)
    return {"version":new,"status":"draft","base":data["base"],"path":str(dest),"branch":branch}


def restore(root, v, destination):
    sha,_=resolve_approved(root,v)
    dest=Path(destination).resolve()
    need(not dest.exists() and not dest.is_relative_to(root), "Restore to a new external worktree only")
    git(root,"worktree","add","--detach",str(dest),sha)
    return {"version":v,"commit":sha,"path":str(dest),"status":"restored"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,required=True)
    subs=parser.add_subparsers(dest="command",required=True)
    p=subs.add_parser("init");p.add_argument("--name",required=True);p.add_argument("--design-core-commit",required=True);p.add_argument("--simulation-commit")
    subs.add_parser("status");subs.add_parser("list");subs.add_parser("checklist");subs.add_parser("check")
    subs.add_parser("audit-components")
    p=subs.add_parser("verify");p.add_argument("--coverage",type=Path,required=True);p.add_argument("--timeout",type=int,default=600);p.add_argument("--test-command",nargs=argparse.REMAINDER,required=True)
    p=subs.add_parser("approve");p.add_argument("--confirmation",required=True)
    p=subs.add_parser("next");p.add_argument("change",choices=["major","minor","patch"]);p.add_argument("--from-version");p.add_argument("--worktree",type=Path)
    p=subs.add_parser("restore");p.add_argument("version");p.add_argument("--worktree",type=Path,required=True)
    p=subs.add_parser("inspect");p.add_argument("version")
    a=parser.parse_args()
    try:
        root=project(a.project)
        if a.command=="init": result=init(root,a.name,a.design_core_commit,a.simulation_commit)
        elif a.command=="status":
            data,*_=validate(root);result={"manifest":data,"gitClean":not git(root,"status","--porcelain")}
        elif a.command=="checklist": result=checklist(root)
        elif a.command=="audit-components":
            data,*_=validate(root, True)
            result={"status":"audited","checks":components.audit(root,data,ROOT)}
        elif a.command=="check": result={"status":"verified","version":check_receipt(root)["version"]}
        elif a.command=="verify": result=verify(root,a.coverage.resolve(),a.test_command,a.timeout)
        elif a.command=="approve": result=approve(root,a.confirmation)
        elif a.command=="next": result=next_draft(root,a.change,a.from_version,a.worktree)
        elif a.command=="restore": result=restore(root,a.version,a.worktree)
        elif a.command=="inspect":
            sha,data=resolve_approved(root,a.version);result={"commit":sha,"manifest":data,"connections":json.loads(git(root,"show",sha+":"+CONNECTIONS))}
        else: result=tags(root)
        print(w.rendered(result),end="")
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
        parser.error(str(exc))

if __name__=="__main__":
    main()
