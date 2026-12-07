"""Check reviewed React component usage and the provenance of vendored implementations."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess

if __package__:
    from . import work_index as w
else:
    import work_index as w

USAGE = "prototype/component-usage.json"
POLICY = 1
SCANNER = Path(__file__).resolve().parent / "prototype-ui-audit" / "scan.mjs"


def initial():
    return {"version": POLICY, "implementations": {}, "screens": {},
            "nativeExceptions": [], "independentExceptions": {},
            "sourceException": None, "simulationSource": None}


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def confirmed(exception):
    return (isinstance(exception, dict) and nonempty(exception.get("reason"))
            and nonempty(exception.get("userApproval")))


def git_bytes(work, *args):
    command = ["git", "--no-replace-objects", "-C", str(work), *args]
    result = subprocess.run(command, capture_output=True, timeout=60, check=False)
    w.need(result.returncode == 0, "Cannot verify component in its pinned Design Core work commit: "
           + result.stderr.decode(errors="replace").strip())
    return result.stdout


def git_blob(work, commit, file):
    return git_bytes(work, "show", commit + ":" + file)


def vendored_entry(root, work, item, folder):
    identifier = item["id"]
    w.need(isinstance(folder, str) and folder.startswith("prototype/vendor/"),
           f"Vendor the verified React source under prototype/vendor for {identifier}")
    commit = item["commit"]
    implementation = f"components/{identifier}/implementations/react"
    build = json.loads(git_blob(work, commit, implementation + "/implementation.json"))
    w.need(build["status"] == "validated" and build["componentId"] == identifier
           and build["platform"] == "react" and build["sourceCommit"] == item["sourceCommit"]
           and build["contractVersion"] == item["contractVersion"]
           and build["version"] == item["implementationVersion"] and build["corrections"] == item["corrections"],
           f"React implementation does not match the verified pin for {identifier}")
    receipt = git_blob(work, commit, implementation + "/evidence/build-verification.json")
    w.need(hashlib.sha256(receipt).hexdigest() == build["verification"]["buildReceiptSha256"],
           f"Recorded build verification differs for {identifier}")
    source = implementation + "/src/"
    paths = git_bytes(work, "ls-tree", "-r", "--name-only", "-z", commit, "--", source)
    files = paths.decode().rstrip("\0").split("\0")
    w.need(bool(files[0]) and all(file.startswith(source) for file in files),
           f"No committed React source for {identifier}")
    for file in files:
        relative = file.removeprefix(source)
        copied = w.file_inside(root, folder + "/" + relative, "prototype/vendor")
        w.need(copied.read_bytes() == git_blob(work, commit, file),
               f"Vendored React source differs from its pinned work commit: {identifier}/{relative}")
    module = PurePosixPath(build["entryPath"])
    w.need(module.parts and module.parts[0] == "src" and implementation + "/" + str(module) in files,
           f"Invalid committed React entry for {identifier}")
    entry = folder + "/" + str(module.relative_to("src"))
    return w.file_inside(root, entry, "prototype/vendor").resolve().relative_to(root.resolve()).as_posix()


def simulation_files(root, work, data, folder):
    if folder is None:
        return []
    w.need(isinstance(folder, str) and folder.startswith("prototype/vendor/"),
           "Declare the vendored simulation src directory under prototype/vendor/")
    commit = data["dependencies"]["simulation"]["commit"]
    files = []
    for name in ("index.js", "store.js", "styles.css"):
        relative = folder + "/" + name
        copied = w.file_inside(root, relative, "prototype/vendor")
        w.need(copied.read_bytes() == git_blob(work, commit, "simulation/src/" + name),
               f"Vendored simulation differs from its pin: {name}")
        files.append(relative.removeprefix("prototype/"))
    return files


def scan(root, data, vendor, simulation):
    node = shutil.which("node")
    w.need(node, "Node is required to verify React component usage")
    payload = {"root": str(root / "prototype"),
               "entry": data["entryPath"].removeprefix("prototype/"), "simulation": simulation,
               "vendor": {path.removeprefix("prototype/"): key for path, key in vendor.items()},
               "screens": {screen["id"]: [ref.removeprefix("prototype/") for ref in screen["codeRefs"]]
                           for screen in data["screens"]}}
    result = subprocess.run([node, str(SCANNER)], input=json.dumps(payload).encode(), timeout=60,
                            capture_output=True, check=False)
    w.need(result.returncode == 0, "Unable to scan prototype React usage. If the parser is missing, run "
           "npm ci --prefix <work>/tools/prototype-ui-audit.\n" + result.stderr.decode(errors="replace").strip())
    return json.loads(result.stdout)


def audit(root, data, work):
    w.need((root / USAGE).is_file(), "Declare locked component usages in " + USAGE + " before review")
    record = w.read_json(root / USAGE)
    w.need(record["version"] == POLICY, "Unknown component usage policy")
    pinned = {component["id"]: component for component in data["dependencies"]["components"]}
    locked = [item for item in pinned.values() if item["sourceCommit"]]
    exception = record["sourceException"]
    w.need(bool(locked) or confirmed(exception),
           "No React component from the locked source. Resolve components before review, "
           "or record explicit user approval for a source exception.")
    w.need(not locked or exception is None, "Remove the unused whole-prototype source exception")

    independent = {item["id"] for item in pinned.values() if item["sourceCommit"] is None}
    approvals = record.get("independentExceptions", {})
    w.need(isinstance(approvals, dict) and set(approvals) == independent
           and all(confirmed(approval) for approval in approvals.values()),
           "Independent reusable components need their own explicit user-approved source exceptions")

    implementations = record["implementations"]
    w.need(isinstance(implementations, dict) and set(implementations) == set(pinned),
           "Record vendored implementations for every pinned component and only those components")
    vendor = {}
    for identifier, row in pinned.items():
        path = vendored_entry(root, work, row, implementations[identifier])
        w.need(path not in vendor, "Multiple components point to the same local entry")
        vendor[path] = identifier

    screens = record["screens"]
    w.need(isinstance(screens, dict) and set(screens) == {row["id"] for row in data["screens"]},
           "Map components for every prototype screen")
    native = record["nativeExceptions"]
    w.need(isinstance(native, list), "Native exceptions must be an array")
    exceptions = set()
    for row in native:
        w.need(confirmed(row) and nonempty(row.get("control")), "Native UI exceptions need a reason and explicit user approval")
        file = w.file_inside(root, row["file"], "prototype").resolve().relative_to(root.resolve()).as_posix()
        key = (file, row["control"])
        w.need(key not in exceptions, f"Duplicate native UI exception: {key}")
        exceptions.add(key)

    simulation = simulation_files(root, work, data, record.get("simulationSource"))
    observed = scan(root, data, vendor, simulation)
    missing = set(pinned) - set(observed["used"])
    w.need(not missing, "Pinned components are imported but not rendered from the entry: " + ", ".join(sorted(missing)))
    checks = {}
    for screen, used in screens.items():
        actual = observed["screens"][screen]
        w.need(not actual["missing"], f"Screen {screen} has codeRefs unreachable from the entry: {actual['missing']}")
        w.need(isinstance(used, list) and sorted(used) == actual["uses"],
               f"Screen {screen} must declare the detected pinned React components: {actual['uses']}")
        for identifier in used:
            checks[f"component-use/{screen}/{identifier}"] = (
                f"Show {identifier} rendered in screen {screen}; review required states, RTL and styling.")
    mapped = {identifier for used in screens.values() for identifier in used}
    w.need(mapped == set(pinned), "Map each pinned component to a screen with an actual use")
    leftovers = set(exceptions)
    for control in observed["controls"]:
        file = "prototype/" + control["file"]
        key = (file, control["control"])
        w.need(key in exceptions, f"Unapproved local UI substitute {key[1]} in {file}:{control['line']}")
        leftovers.discard(key)
    w.need(not leftovers, "Remove unused native UI exceptions: " + ", ".join(map(str, sorted(leftovers))))
    return checks
