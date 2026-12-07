#!/usr/bin/env python3
"""Read-only entry points for the Design Core 1 skill: environment, lookup and project state."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

if __package__:
    from . import component_build as b, prototype as p, target as t, version as v, work_index as w
else:
    import component_build as b
    import prototype as p
    import target as t
    import version as v
    import work_index as w

ROOT=Path(__file__).resolve().parents[1]
ARCHITECTURE_VERSION="1.0.0"
SKILL_VERSION="1.0.1"
FAILURES=(ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError)


def doctor(root=ROOT, source_checkout=None):
    v.check(root)
    cfg=w.read_json(root/"system.json")
    w.need(cfg["system"]["architectureVersion"]==ARCHITECTURE_VERSION and cfg["skill"]["version"]==SKILL_VERSION,
           "Design Core work repository is incompatible with this skill version")
    head=p.git(root,"rev-parse","HEAD",check=False)
    top=p.git(root,"rev-parse","--show-toplevel",check=False)
    checkout=head.returncode==0 and top.returncode==0 and Path(top.stdout.decode().strip()).resolve()==root.resolve()
    source_verified=False
    if source_checkout is not None:
        b.PinnedSource(source_checkout,cfg["source"],root)
        source_verified=True
    return {"skillVersion":SKILL_VERSION,"workRepository":cfg["system"]["repository"],
            "workCheckout":checkout,"workCommit":head.stdout.decode().strip() if checkout else None,
            "workClean":not p.git(root,"status","--porcelain") if checkout else None,
            "sourcePin":cfg["source"],"sourceCheckoutVerified":source_verified,
            "skillReleasedVersion":cfg["system"]["skillReleasedVersion"],
            "simulationVersion":w.read_json(root/"simulation/package.json")["version"],
            "availableTools":{name:bool(shutil.which(name)) for name in ("git","python3","node","npm")}}


def lookup(root, query, platform=None, source_checkout=None, limit=20):
    w.need(p.text(query) and isinstance(limit,int) and 1<=limit<=100,"Provide a query and limit 1–100")
    if platform:
        w.need(b.c.valid_platform(platform),"Invalid platform")
    cfg=w.read_json(root/"system.json")
    source=b.PinnedSource(source_checkout,cfg["source"],root) if source_checkout is not None else None
    with tempfile.TemporaryDirectory() as tmp:
        path=None
        if source:
            path=Path(tmp)/"index.json"
            path.write_bytes(source.index_bytes)
        inventory=w.generate(root,path,lookup_only=True)
    work=w.query(inventory,query)  # retain components even when target implementation is missing
    term=query.casefold()
    def match(entry):
        fields=[entry.get("id",""),entry.get("name",""),entry.get("purpose",""),*entry.get("keywords",[]),*entry.get("lookup",[])]
        return any(term in x.casefold() for x in fields if isinstance(x,str))
    originals=sorted((entry for entry in source.entries.values() if match(entry)),
                     key=lambda x:(x["id"].casefold()!=term,x["id"])) if source else []
    return {"query":query,"platform":platform,"workMatches":len(work),
            "work":[{"id":row["id"],"name":row["name"],"status":row["status"],"origin":row["origin"],
                     "contract":row["contract"],"implementations":{k:{"version":x["version"],"status":x["status"],"reasons":x["reasons"]}
                     for k,x in row["implementations"].items() if platform is None or k==platform}}
                     for row in work[:limit]],
            "sourceChecked":source is not None,"workSourceProvenanceVerified":source is not None,"sourceMatches":len(originals) if source else None,
            "source":[{k:row.get(k) for k in ("id","name","purpose","specificationPath","sourcePath")} for row in originals[:limit]],
            "reuseRequires":"component_build.py plan; lookup is not an approval or reuse decision"}


def attempt(check):
    try:
        check()
        return {"valid":True}
    except FAILURES as exc:
        return {"valid":False,"reason":str(exc)}


def status(root):
    root=p.project(root)
    result={"project":str(root),"gitClean":not p.git(root,"status","--porcelain"),
            "prototype":None,"application":None}
    if (root/p.MANIFEST).is_file():
        data=p.manifest(root)
        p.version_ok(data["version"])
        w.need(data["status"] in {"draft","approved"},"Invalid active prototype state")
        state={"version":data["version"],"status":data["status"],"base":data["base"],
               "verification":attempt(lambda:p.check_receipt(root)) if (root/p.RECEIPT).exists() else {"valid":False,"reason":"No verification receipt"}}
        if data["status"]=="approved":
            def approved():
                sha,record=p.resolve_approved(root,data["version"])
                w.need(record==data and not p.git(root,"diff",sha,"--","prototype"),"Active prototype differs from approved tag")
            state["approvedSnapshot"]=attempt(approved)
            if state["approvedSnapshot"]["valid"]:
                state["verification"]={"valid":True}
            state["availableActions"]=["inspect-approved","restore-approved","new-prototype-version","start-target-only-if-explicitly-requested"] if state["approvedSnapshot"]["valid"] else ["repair-or-restore-approved-snapshot"]
        else:
            state["availableActions"]=["continue-same-draft","verify-prototype"]
            if state["verification"]["valid"]:
                state["availableActions"].append("await-explicit-user-approval")
        result["prototype"]=state
    else:
        result["prototype"]={"status":"absent","availableActions":["create-react-prototype-if-requested"]}
    result["approvedPrototypeTags"]=p.git(root,"tag","--list","prototype/v*").splitlines()
    if (root/t.MANIFEST).is_file():
        m,_,_=t.contextual(root)
        state={"version":m["version"],"status":m["status"],"phase":m["phase"],"selectedPrototype":m["prototype"],"platform":m["platform"]}
        if m["status"]=="approved":
            def approved_app():
                sha,record=t.resolve_app(root,m["version"])
                w.need(record==m and not p.git(root,"diff",sha,"--",t.DIR,*m["productionPaths"],*m["testPaths"]),"Active application differs from approved tag")
            state["approvedSnapshot"]=attempt(approved_app)
            state["availableActions"]=["new-app-version","restore-approved"] if state["approvedSnapshot"]["valid"] else ["repair-or-restore-approved-snapshot"]
        elif m["phase"] in {"ui","ui-verified"}:
            state["verification"]=attempt(lambda:t.verified(root)) if (root/t.UI_REPORT).exists() else {"valid":False,"reason":"No UI receipt"}
            state["availableActions"]=["build-target-ui","verify-ui"]
            if m["phase"]=="ui-verified" and state["verification"]["valid"]:
                state["availableActions"].append("begin-integration-after-clean-commit")
        else:
            state["baseline"]=attempt(lambda:t.check_baseline(root,m))
            state["verification"]=attempt(lambda:t.verified(root,True)) if (root/t.FINAL_REPORT).exists() else {"valid":False,"reason":"No final receipt"}
            state["availableActions"]=["connect-real-functionality","verify-final"] if state["baseline"]["valid"] else ["restore-verified-ui-baseline"]
            if m["phase"]=="final-verified" and state["baseline"]["valid"] and state["verification"]["valid"]:
                state["availableActions"].append("await-explicit-user-approval")
        result["application"]=state
    else:
        result["application"]={"status":"absent","availableActions":["start-target-only-from-selected-approved-prototype-and-explicit-request"]}
    result["approvedAppTags"]=p.git(root,"tag","--list","app/v*").splitlines()
    result["tagNote"]="Listed tag names are discovery only. Validate selected snapshots with prototype.py or target.py before use."
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-checkout",type=Path)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    s=sub.add_parser("lookup");s.add_argument("query");s.add_argument("--platform");s.add_argument("--limit",type=int,default=20)
    s=sub.add_parser("status");s.add_argument("--project",type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.command=="doctor":result=doctor(ROOT,args.source_checkout)
        elif args.command=="lookup":result=lookup(ROOT,args.query,args.platform,args.source_checkout,args.limit)
        else:result=status(args.project)
        print(w.rendered(result),end="")
    except FAILURES as exc:parser.error(str(exc))

if __name__=="__main__":main()
