#!/usr/bin/env python3
"""Non-mutating version and repository foundation tools."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
NAMESPACES = {"openai", "ainativekit", "mcpcn", "design-core"}

def parse(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError("Expected MAJOR.MINOR.PATCH with non-negative integers")
    return tuple(map(int, value.split(".")))

def next_version(value, change):
    major, minor, patch = parse(value)
    if change == "major":
        return f"{major + 1}.0.0"
    if change == "minor":
        return f"{major}.{minor + 1}.0"
    if change == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError("Invalid change type")

def tag_name(kind, version, component=None, platform=None):
    parse(version)
    if kind in {"contract", "implementation"}:
        parts = component.split("/") if component else []
        if len(parts) != 2 or parts[0] not in NAMESPACES or not SLUG.fullmatch(parts[1]):
            raise ValueError("Use a valid source-qualified component id")
        if kind == "implementation":
            if not platform or not SLUG.fullmatch(platform) or platform == "contract":
                raise ValueError("Use a valid platform slug other than contract")
        elif platform:
            raise ValueError("Contract tags cannot include a platform")
        return f"component/{component}/{platform if kind == 'implementation' else 'contract'}/v{version}"
    if kind not in {"system", "simulation", "prototype", "app"} or component or platform:
        raise ValueError("Invalid tag scope or unused component/platform arguments")
    return f"{'design-core' if kind == 'system' else kind}/v{version}"

def check(root=ROOT):
    data = json.loads((root / "system.json").read_text(encoding="utf-8"))
    src, system, layout, release = (data[k] for k in ("source", "system", "layout", "release"))
    for v in (data["schemaVersion"], system["architectureVersion"], system["skillTargetVersion"], src["version"]):
        parse(v)
    if system["repository"] != "neti8754/design-core" or src["repository"] != "neti8754/design-core-sources" or src["access"] != "read-only":
        raise ValueError("Distinct work repository and read-only source are required")
    if src["tag"] != "v" + src["version"] or any(not re.fullmatch(r"[0-9a-f]{40}", src[k]) for k in ("commit", "sourceTreeSha")):
        raise ValueError("Source must be pinned to a tag, commit and source-tree SHA")
    if src["version"] == "1.0.0" and (src["commit"], src["sourceTreeSha"]) != ("e097b8b0b90ee882c86e51b5239434ce112008dc", "3db08a2ad51e353e0c2bcd79c508da489d70f85a"):
        raise ValueError("Source v1.0.0 pin changed")
    if set(layout["sourceNamespaces"]) != NAMESPACES:
        raise ValueError("Unexpected component namespace")
    if release["tagPrefix"] != "design-core/v":
        raise ValueError("Unexpected system tag prefix")
    for v in (system["skillReleasedVersion"], release["releasedVersion"], release["simulationReleasedVersion"]):
        if v is not None:
            parse(v)
    sim = data["simulation"]
    if sim["packagePath"] != "simulation/package.json" or sim["tagPrefix"] != "simulation/v":
        raise ValueError("Unexpected simulation package or tag prefix")
    package = json.loads((root / sim["packagePath"]).read_text(encoding="utf-8"))
    current_simulation = parse(package["version"])
    if package["name"] != "@design-core/simulation":
        raise ValueError("Unexpected simulation package identity")
    if release["simulationReleasedVersion"] is not None and parse(release["simulationReleasedVersion"]) > current_simulation:
        raise ValueError("Released simulation version cannot exceed current package version")
    skill = data["skill"]
    if skill["version"] != system["skillTargetVersion"] or skill["path"] != "skills/design-core/SKILL.md" or skill["contextTool"] != "tools/skill_context.py":
        raise ValueError("Unexpected skill identity or version")
    for path in (skill["path"], skill["contextTool"]):
        if not (root / path).is_file():
            raise ValueError(f"Missing skill file: {path}")
    for p in [system["architecturePath"], release["policyPath"], "docs/repository-layout.md", "README.md"]:
        if not (root / p).is_file():
            raise ValueError(f"Missing file: {p}")
    for p in [layout["components"], layout["simulation"], layout["skill"], layout["tools"], layout["tests"], layout["governance"]] + [f"{layout['components']}/{ns}" for ns in NAMESPACES]:
        if not (root / p).is_dir():
            raise ValueError(f"Missing directory: {p}")
    return "Foundation manifest and directory layout validated (local checks only)."

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("next")
    p.add_argument("version")
    p.add_argument("change", choices=["major", "minor", "patch"])
    p = sub.add_parser("tag-name")
    p.add_argument("kind", choices=["system", "contract", "implementation", "simulation", "prototype", "app"])
    p.add_argument("version")
    p.add_argument("--component")
    p.add_argument("--platform")
    sub.add_parser("check")
    args = parser.parse_args()
    try:
        if args.command == "next":
            print(next_version(args.version, args.change))
        elif args.command == "tag-name":
            print(tag_name(args.kind, args.version, args.component, args.platform))
        else:
            print(check())
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
