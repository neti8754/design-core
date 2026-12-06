#!/usr/bin/env python3
"""Resolve append-only component correction journals without modifying source."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FILE = re.compile(r"(\d{6})-([a-z0-9]+(?:-[a-z0-9]+)*)\.json")
KINDS = {"design", "behavior", "technical"}
NAMESPACES = {"openai", "ainativekit", "mcpcn", "design-core"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def strings(value, required=False):
    return isinstance(value, list) and (bool(value) or not required) and all(nonempty(s) for s in value)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def valid_platform(value):
    return isinstance(value, str) and SLUG.fullmatch(value) and value not in {"general", "contract"}


def scope_path(folder, scope):
    require(scope == "general" or valid_platform(scope), "Invalid correction scope")
    path = folder / "corrections/general" if scope == "general" else folder / "implementations" / scope / "corrections"
    for p in [path, *path.parents]:
        require(not p.is_symlink(), f"Symlink forbidden: {p}")
        if p == folder:
            break
    return path


def apply_event(event, identity, scope, active):
    require(isinstance(event, dict) and event.get("id") == identity, f"Correction ID/path mismatch: {identity}")
    action = event.get("action")
    require(action in ("add", "replace", "revoke"), f"Invalid correction action: {identity}")
    require(nonempty(event.get("reason")), f"Missing reason: {identity}")
    allowed = {"id", "action", "reason"}
    target = event.get("target")
    if action != "add":
        allowed.add("target")
        require(isinstance(target, str) and target in active, f"Target must be active in same scope: {identity}")
    if action != "revoke":
        allowed.update({"kind", "problem", "expected", "solution", "checks", "failedAttempts", "appliesTo", "scopeReason"})
        kind = event.get("kind")
        require(isinstance(kind, str) and kind in KINDS, f"Invalid correction kind: {identity}")
        require(scope != "general" or kind != "technical", "Technical fixes must be platform-specific")
        for key in ("problem", "expected", "solution"):
            require(nonempty(event.get(key)), f"Missing {key}: {identity}")
        require(strings(event.get("checks"), True), f"Missing acceptance checks: {identity}")
        require(strings(event.get("failedAttempts")), f"Invalid failedAttempts: {identity}")
        applies = event.get("appliesTo")
        if scope == "general":
            require(applies == "all" or (isinstance(applies, list) and bool(applies) and all(valid_platform(p) for p in applies) and len(set(applies)) == len(applies)), "General appliesTo must be all or a unique platform list")
            if applies != "all":
                require(nonempty(event.get("scopeReason")), "Limited general applicability requires justification")
        else:
            require(applies == [scope], "Platform-specific correction cannot affect other platforms")
            require(nonempty(event.get("scopeReason")), "Platform-specific correction requires justification")
        if "scopeReason" in event:
            require(nonempty(event["scopeReason"]), "Invalid scopeReason")
    require(set(event) <= allowed, f"Unknown fields in {identity}: {set(event) - allowed}")
    if action != "add":
        del active[target]
    if action != "revoke":
        active[identity] = event


def read_scope(folder, scope, candidate=None):
    path = scope_path(folder, scope)
    active, history = {}, []
    if path.exists():
        require(path.is_dir(), f"Invalid correction directory: {path}")
        files = sorted(p for p in path.iterdir() if p.name != ".gitkeep")
    else:
        files = []
    for i, p in enumerate(files, 1):
        match = FILE.fullmatch(p.name)
        require(match and int(match[1]) == i and p.is_file() and not p.is_symlink(), f"Expected sequential correction file {i:06d}: {p}")
        event = json.loads(p.read_text(encoding="utf-8"))
        apply_event(event, scope + "/" + p.stem, scope, active)
        history.append(event)
    if candidate is not None:
        name, event = candidate
        match = FILE.fullmatch(name)
        require(match and int(match[1]) == len(files) + 1, "Candidate must be next journal entry")
        apply_event(event, scope + "/" + name[:-5], scope, active)
        history.append(event)
    return {"active": list(active.values()), "history": history}


def scopes(folder):
    targets = folder / "implementations"
    require(not targets.is_symlink(), "Unsafe implementations directory")
    if not targets.exists():
        return []
    require(targets.is_dir(), "Invalid implementations directory")
    result = []
    for p in sorted(targets.iterdir()):
        if p.is_dir() or p.is_symlink():
            require(not p.is_symlink() and valid_platform(p.name), f"Invalid platform: {p}")
            result.append(p.name)
    return result


def journals(folder):
    return {scope: read_scope(folder, scope) for scope in ["general", *scopes(folder)]}


def plan(journal, target=None):
    """None means the general contract; a platform receives relevant general + local."""
    require(target is None or valid_platform(target), "Invalid platform")
    general = journal["general"]["active"]
    if target is None:
        events = general
    else:
        events = [e for e in general if e["appliesTo"] == "all" or target in e["appliesTo"]]
        events += journal.get(target, {"active": []})["active"]
    applied = [{"id": e["id"], "revision": digest(e)} for e in events]
    return {"revision": digest(applied), "applied": applied, "requirements": events}


def receipt(p):
    return {"revision": p["revision"], "applied": p["applied"]}


def matching(recorded, p):
    return recorded == receipt(p)


def summary(journal):
    return {scope: {"active": [e["id"] for e in data["active"]], "historyCount": len(data["history"])}
            for scope, data in journal.items()}


def component(root, identifier):
    parts = identifier.split("/")
    require(len(parts) == 2 and parts[0] in NAMESPACES and SLUG.fullmatch(parts[1]), "Invalid component ID")
    folder = root / "components" / identifier
    require(folder.resolve().is_relative_to((root / "components").resolve()) and all(not p.is_symlink() for p in (folder, folder.parent, folder.parent.parent)), "Unsafe component path")
    path = folder / "component.json"
    require(path.is_file() and not path.is_symlink(), "Component must already be registered")
    require(json.loads(path.read_text(encoding="utf-8"))["id"] == identifier, "Component ID mismatch")
    return folder


def append(folder, scope, slug, event):
    require(isinstance(slug, str) and SLUG.fullmatch(slug), "Invalid correction slug")
    journals(folder)  # Reject malformed existing journals before changing anything.
    log = read_scope(folder, scope)
    name = f"{len(log['history']) + 1:06d}-{slug}.json"
    require(FILE.fullmatch(name), "Journal sequence limit reached")
    read_scope(folder, scope, (name, event))
    path = scope_path(folder, scope) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(event, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for command in ("plan", "history", "append"):
        sub = subs.add_parser(command)
        sub.add_argument("component")
        if command == "plan":
            sub.add_argument("--platform")
        elif command == "append":
            sub.add_argument("--scope", required=True)
            sub.add_argument("--slug", required=True)
            sub.add_argument("--event", type=Path, required=True)
    args = parser.parse_args()
    try:
        folder = component(ROOT, args.component)
        if args.command == "append":
            path = append(folder, args.scope, args.slug, json.loads(args.event.read_text(encoding="utf-8")))
            print(path.relative_to(ROOT))
            print("Rebuild/check work index in the same change.")
        else:
            data = journals(folder)
            result = plan(data, args.platform) if args.command == "plan" else data
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
