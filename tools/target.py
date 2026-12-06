#!/usr/bin/env python3
"""Project-local transition from an approved prototype to a verified real application."""
import argparse
import io
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

if __package__:
    from . import prototype as p, version, component_build as build, corrections as c
else:
    import prototype as p
    import version
    import component_build as build
    import corrections as c

ROOT = Path(__file__).resolve().parents[1]
DIR = "design-core-target"
MANIFEST = DIR + "/manifest.json"
MAPPING = DIR + "/component-map.json"
CONNECTIONS = DIR + "/connections.json"
EVIDENCE = DIR + "/evidence"
UI_REPORT = EVIDENCE + "/ui-verification.json"
FINAL_REPORT = EVIDENCE + "/final-verification.json"
MARK = re.compile(r"@dc-target\s+([a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*)")
CODE_EXT = {".js",".jsx",".ts",".tsx",".mjs",".cjs",".kt",".kts",".java",".swift",".php",".html",".css",".scss",".xml",".json",".yaml",".yml",".py",".dart",".vue",".svelte",".gradle",".cs",".rb"}
GENERATED = {"node_modules","dist","build","target",".gradle",".git","__pycache__","coverage",".dart_tool","Pods"}
FORBIDDEN = {"prototype","mock","mocks","fixtures","__mocks__","simulation"}
SIM_TOKENS = re.compile(r"@design-core/simulation|\b(?:SimulationToolbar|SimulationProvider|useMockValue|createSimulation|runMock)\b|@dc-mock|(?:prototype[/\\](?:mock|simulation))|(?:[\"'][^\"'\n]*[/\\](?:mock|mocks|fixtures|simulation)(?:[/\\][^\"'\n]*)?[\"'])")


def need(ok, msg):
    p.need(ok,msg)


def read(root, path):
    return build.w.read_json(root/path)


def safe_path(value):
    need(isinstance(value,str) and value and not value.startswith("/") and "\\" not in value and all(x not in {"",".",".."} for x in value.split("/")), "Unsafe project relative path")
    need(value.split("/")[0] not in {"prototype", DIR, ".git"}, "Target code must be separate from prototype and management metadata")
    return value


def root_path(root, value):
    value=safe_path(value)
    path=root/value
    need(path.exists() and path.resolve().is_relative_to(root.resolve()) and not any(x.is_symlink() for x in [path,*[y for y in path.parents if y.is_relative_to(root) and y!=root]]), "Missing/unsafe target path: "+value)
    return path


def declared_paths(root, m):
    prod=m["productionPaths"]; tests=m["testPaths"]
    need(p.strings(prod,True) and p.strings(tests,True), "Declare production and test paths explicitly")
    all_paths=prod+tests
    need(len(all_paths)==len(set(all_paths)), "Duplicate target paths")
    for v in all_paths:
        root_path(root,v)
    for a in all_paths:
        for b in all_paths:
            need(a==b or not Path(a).is_relative_to(Path(b)), "Target path roots must not overlap")
    return prod,tests


def files_under(root, names, production=False):
    found=set()
    for name in names:
        item=root_path(root,name)
        def add(f):
            need(not f.is_symlink(),"Symlink in target: "+str(f))
            if production:
                need(not any(part.lower() in FORBIDDEN for part in f.relative_to(root).parts),"Mock/simulation file in production: "+str(f))
                need(not (f.name.startswith(".env") and f.name!=".env.example"),"Secret file in production snapshot")
            found.add(f)
        if item.is_file():
            add(item);continue
        for folder,dirs,files in os.walk(item,followlinks=False):
            folder=Path(folder)
            for d in list(dirs):
                if d in GENERATED:
                    dirs.remove(d)
                else:
                    need(not (folder/d).is_symlink(),"Symlink in target")
                    if production:
                        need(d.lower() not in FORBIDDEN,"Mock/simulation directory in production: "+str(folder/d))
            for file in files:
                add(folder/file)
    return sorted(found)


def approved_prototype(root, v):
    sha,m=p.resolve_approved(root,v)
    raw=p.git(root,"show",sha+":"+p.CONNECTIONS)
    data=json.loads(raw)
    return {"version":v,"commit":sha},m,p.named_rows(data["entries"],"prototype connection")


def initial_records(entries):
    return [{"id":key,"status":"omitted" if value["targetBehavior"]=="omit" else "pending",
             "uiRefs":[],"implementationRefs":[]} for key,value in entries.items()]


def init(root, v, platform, production, tests, request):
    need(c.valid_platform(platform) and p.text(request),"Explicit implementation request and valid target platform required")
    need(not (root/DIR).exists(),"Target management already exists; refusing overwrite")
    for path in production+tests:
        safe_path(path)
    need(p.strings(production,True) and p.strings(tests,True),"Provide intended production and test paths")
    pin,proto,entries=approved_prototype(root,v)
    m={"schemaVersion":"1.0.0","version":"1.0.0","status":"draft","phase":"ui",
       "prototype":pin,"platform":platform,"request":request,"base":None,"change":"initial",
       "productionPaths":production,"testPaths":tests,"uiBaseline":None,"approval":None}
    (root/DIR).mkdir()
    p.atomic(root/MANIFEST,m)
    p.atomic(root/MAPPING,[])
    p.atomic(root/CONNECTIONS,initial_records(entries))
    (root/EVIDENCE).mkdir()
    (root/EVIDENCE/".gitkeep").touch()
    return m


def contextual(root, git_root=None):
    m=read(root,MANIFEST)
    p.version_ok(m["version"])
    need(m["schemaVersion"]=="1.0.0" and c.valid_platform(m["platform"]) and p.text(m["request"]),"Invalid target manifest")
    need(m["status"] in {"draft","approved"} and m["phase"] in {"ui","ui-verified","integration","final-verified"},"Invalid target phase")
    need((m["status"]=="draft" and m["approval"] is None) or (m["status"]=="approved" and m["phase"]=="final-verified" and p.text(m["approval"])),"Invalid approval state")
    need(m["change"] in {"initial","minor","major","patch"},"Invalid change")
    if m["base"] is None:
        need(m["version"]=="1.0.0" and m["change"]=="initial","Only initial version has no base")
    else:
        need(m["change"]!="initial" and p.sha_ok(m["base"]["commit"]) and version.parse(m["version"])>version.parse(m["base"]["version"]),"Invalid app base")
    pin,proto,entries=approved_prototype(git_root or root,m["prototype"]["version"])
    need(pin==m["prototype"],"Prototype pin changed; never use mutable prototype code")
    return m,proto,entries


def handoff(root):
    m,proto,entries=contextual(root)
    records={row["id"]:row for row in read(root,CONNECTIONS)}
    need(set(records)==set(entries),"Connection inventory does not match selected prototype")
    return {"application":m,"prototypeDependencies":proto["dependencies"],"screens":proto["screens"],
            "flows":proto["flows"],"connections":[{"requirement":item,"target":records[key]} for key,item in entries.items()],
            "componentMappings":read(root,MAPPING)}


def component_plan(root, source_checkout=None, work_root=ROOT):
    m,proto,_=contextual(root)
    result=[]
    for item in proto["dependencies"]["components"]:
        plan=build.make_plan(work_root,item["id"],m["platform"],source_checkout)
        result.append({"id":item["id"],"prototype":item,"decision":plan["decision"],"reasons":plan["reasons"],
                       "target":plan["implementation"],"contract":plan["contract"]})
    return result


def record_component(root, identifier, reason=None, source_checkout=None, work_root=ROOT):
    m,proto,_=contextual(root)
    need(m["status"]=="draft" and m["phase"]=="ui","Map components while building target UI")
    item=next((x for x in proto["dependencies"]["components"] if x["id"]==identifier),None)
    need(item is not None,"Component not declared in approved prototype")
    p.clean(work_root)
    sha=p.git(work_root,"rev-parse","HEAD")
    plan=build.make_plan(work_root,identifier,m["platform"],source_checkout)
    need(plan["decision"]=="reuse","Target component must pass component-build gate before mapping")
    contract=plan["contract"]["version"]
    need(contract==item["contractVersion"] or p.text(reason),"Changed common contract requires explicit compatibility review")
    target=plan["implementation"]
    row={"id":identifier,"platform":m["platform"],"contractVersion":contract,
         "implementationVersion":target["version"],"commit":sha,
         "sourceCommit":plan["source"]["commit"] if plan["source"] else None,
         "corrections":target["applicableCorrections"],"buildInputRevision":plan["inputRevision"],
         "compatibilityReason":reason}
    existing=read(root,MAPPING)
    rows={x["id"]:x for x in existing}
    need(len(rows)==len(existing),"Duplicate component mapping")
    folder=work_root/plan["paths"]["component"]
    tracked(work_root,[f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts and ".git" not in f.parts])
    rows[identifier]=row
    p.atomic(root/MAPPING,list(rows.values()))
    return row


def validate_mapping(root,m,proto):
    rows={}  # component IDs include a slash; validate against approved IDs
    for row in read(root,MAPPING):
        key=row["id"]
        need(key not in rows,"Duplicate component mapping")
        rows[key]=row
    source={x["id"]:x for x in proto["dependencies"]["components"]}
    need(set(rows)==set(source),"Map every approved React component to a validated target implementation")
    for key,row in rows.items():
        need(row["platform"]==m["platform"] and p.sha_ok(row["commit"]) and row["sourceCommit"]==source[key]["sourceCommit"],"Wrong target component provenance")
        p.version_ok(row["contractVersion"]);p.version_ok(row["implementationVersion"])
        need(row["contractVersion"]==source[key]["contractVersion"] or p.text(row.get("compatibilityReason")),"Contract compatibility review missing")
        receipt=row["corrections"]
        need(isinstance(receipt["applied"],list) and p.digest(p.canon(receipt["applied"]))==receipt["revision"],"Invalid target correction receipt")
        ids=set()
        for applied in receipt["applied"]:
            need(p.text(applied["id"]) and applied["id"] not in ids and isinstance(applied["revision"],str) and p.HASH.fullmatch(applied["revision"]),"Invalid target correction entry")
            ids.add(applied["id"])
        need(isinstance(row["buildInputRevision"],str) and p.HASH.fullmatch(row["buildInputRevision"]),"Target component build receipt missing")
    return rows


def validate(root, final=False, git_root=None):
    m,proto,entries=contextual(root,git_root)
    prod,tests=declared_paths(root,m)
    pf=files_under(root,prod,True);tf=files_under(root,tests)
    need(any(f.suffix.lower() in CODE_EXT for f in pf) and any(f.name!=".gitkeep" for f in tf),"Actual target code and tests required")
    by_path={f.relative_to(root).as_posix():f for f in pf}
    markers={}
    for name,f in by_path.items():
        if f.suffix.lower() in CODE_EXT:
            content=f.read_text(encoding="utf-8")
            need(not SIM_TOKENS.search(content),"Simulation or mock reference in production: "+name)
            need(not (final and "@dc-unconnected" in content),"Unconnected production implementation: "+name)
            for key in MARK.findall(content):
                markers.setdefault(key,set()).add(name)
    rows=p.named_rows(read(root,CONNECTIONS),"target connection")
    need(set(rows)==set(entries),"Target mapping must account for every prototype binding, including omitted")
    for key,source in entries.items():
        row=rows[key];mode=source["targetBehavior"]
        need(set(row)=={"id","status","uiRefs","implementationRefs"},"Invalid target connection fields")
        if mode=="omit":
            need(row["status"]=="omitted" and row["uiRefs"]==[] and row["implementationRefs"]==[] and key not in markers,"Simulation-only item must not enter target: "+key)
            continue
        expected="connected" if mode=="real" else "local-implemented"
        need(row["status"] in {"pending",expected} and (not final or row["status"]==expected),"Unfinished or incorrectly classified connection: "+key)
        need(p.strings(row["uiRefs"],True) and p.strings(row["implementationRefs"]),"Missing target UI refs: "+key)
        if row["status"]==expected:
            need(row["implementationRefs"],"Missing implementation ref: "+key)
        else:
            need(not row["implementationRefs"],"Pending connection cannot claim implemented code")
        refs=set(row["uiRefs"]+row["implementationRefs"])
        need(refs<=set(by_path) and markers.get(key,set())==refs,"Target code markers must match references for "+key)
    need(set(markers)<=set(entries),"Undeclared target binding marker")
    mappings=validate_mapping(root,m,proto)
    cases={"review/design-parity":"Compare with approved prototype: geometry, styling, interaction and all states",
           "review/no-simulation":"Inspect production dependency graph, bundle and code for simulation/mock data",
           "review/target-build":"Build and run actual target interface",
           "review/accessibility-rtl-responsive":"Target accessibility, RTL and adaptive layout"}
    for key,row in p.named_rows(proto["screens"],"screen").items():
        for state in row["states"]:
            cases["screen/"+key+"/"+p.digest(state.encode())]=state
    for key,row in p.named_rows(proto["flows"],"flow").items():
        cases["flow/"+key]=row["expected"]
    for key in mappings:
        cases["component/"+key]="Verify mapped target component parity and supported variants"
    for key,source in entries.items():
        if source["targetBehavior"]=="omit":
            cases["omit/"+key]="Confirm absent from target"
        else:
            cases["ui/"+key]=source["description"]+" — UI and state presentation"
            for state in source["states"]:
                cases["ui/"+key+"/state/"+p.digest(state.encode())]=state
            for error in source["errors"]:
                cases["ui/"+key+"/error/"+p.digest(error.encode())]=error
            if final:
                cases["implementation/"+key]=source["expected"]
                for kind in ("states","errors"):
                    for value in source[kind]:
                        cases["implementation/"+key+"/"+kind+"/"+p.digest(value.encode())]=value
    if final:
        cases.update({"review/real-services":"Run actual target integrations using authorized safe test accounts/environments",
                      "review/permissions-and-errors":"Actual authorization, failure, data persistence and destructive-action safeguards",
                      "review/production-build":"Production build and dependency/bundle audit; no fake services or simulator"})
    return m,cases,pf,tf


def fingerprint(root,m,pf,tf):
    h=hashlib.sha256()
    metadata={**m,"phase":"ui","status":"draft","approval":None}
    h.update(p.canon(metadata))
    for file in sorted(set(pf+tf+[root/MAPPING,root/CONNECTIONS])):
        path=file.relative_to(root).as_posix().encode();raw=file.read_bytes()
        h.update(len(path).to_bytes(8,"big")+path+len(raw).to_bytes(8,"big")+raw)
    return h.hexdigest()


def report_path(final):
    return FINAL_REPORT if final else UI_REPORT


def log_path(final):
    return EVIDENCE+("/final-test.log" if final else "/ui-test.log")


def evidence(root,cases,coverage):
    need(isinstance(coverage,dict) and set(coverage)==set(cases),"Every target verification case must be recorded")
    result={}
    for key,item in coverage.items():
        need(item.get("result")=="passed" and p.strings(item.get("evidence"),True),"Failed/missing target case: "+key)
        for name in item["evidence"]:
            need(name not in {UI_REPORT,FINAL_REPORT,log_path(False),log_path(True)},"Use actual case evidence, not generated report")
            file=build.w.file_inside(root,name,EVIDENCE)
            result[name]=p.digest(file.read_bytes())
    return result


def verified(root,final=False,git_root=None):
    m,cases,pf,tf=validate(root,final,git_root)
    r=read(root,report_path(final))
    need(r["version"]==m["version"] and r["inputRevision"]==fingerprint(root,m,pf,tf) and r["exitCode"]==0 and p.argv(r["command"]),"Target verification stale")
    log=build.w.file_inside(root,log_path(final),EVIDENCE)
    need((not final or p.text(r["testEnvironment"])) and r["evidenceHashes"]==evidence(root,cases,r["coverage"]) and r["logHash"]==p.digest(log.read_bytes()),"Target evidence changed or missing test environment")
    return r


def verify(root,final,coverage_path,command,test_environment=None,timeout=600):
    m,cases,pf,tf=validate(root,final)
    need(m["status"]=="draft" and m["phase"] in ({"integration","final-verified"} if final else {"ui","ui-verified"}),"Wrong target phase; complete prior gate first")
    if final:
        check_baseline(root,m,p.git(root,"rev-parse","HEAD"))
        need(p.text(test_environment),"Describe actual authorized integration test environment")
    else:
        # Initial interface is built with explicit unconnected entries, not fake operations.
        if m["base"] is None:
            _,_,entries=contextual(root)
            need(all(row["status"]=="pending" for row in read(root,CONNECTIONS) if entries[row["id"]]["targetBehavior"]=="real"),"Initial UI gate precedes real integrations")
    need(p.argv(command) and isinstance(timeout,int) and 0<timeout<=3600,"Explicit test command required")
    revision=fingerprint(root,m,pf,tf)
    run=subprocess.run(command,cwd=root,capture_output=True,timeout=timeout,check=False)
    log=run.stdout+b"\n--- stderr ---\n"+run.stderr
    need(run.returncode==0,"Target tests failed: "+log[-4000:].decode(errors="replace"))
    new,new_cases,new_pf,new_tf=validate(root,final)
    need(fingerprint(root,new,new_pf,new_tf)==revision and new_cases==cases,"Target inputs changed during tests")
    coverage=build.w.read_json(coverage_path)
    hashes=evidence(root,cases,coverage)
    (root/log_path(final)).write_bytes(log)
    p.atomic(root/report_path(final),{"version":m["version"],"inputRevision":revision,"command":command,"exitCode":0,
                                   "coverage":coverage,"evidenceHashes":hashes,"logHash":p.digest(log),"testEnvironment":test_environment})
    m["phase"]="final-verified" if final else "ui-verified"
    p.atomic(root/MANIFEST,m)
    return {"phase":m["phase"],"version":m["version"],"checks":len(cases)}


def tracked(root, files):
    known=set(p.git(root,"ls-files","-z").split("\0"))
    for f in files:
        need(f.relative_to(root).as_posix() in known,"Target input/evidence not committed: "+str(f))


def snapshot(root,sha,final):
    manifest=json.loads(p.git(root,"show",sha+":"+MANIFEST))
    paths=[DIR,*manifest["productionPaths"],*manifest["testPaths"]]
    for name in paths[1:]:safe_path(name)
    archive=p.git(root,"archive","--format=tar",sha,*paths,check=False)
    need(archive.returncode==0,"Unable to read target Git snapshot")
    with tempfile.TemporaryDirectory() as temp:
        dst=Path(temp)
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            for row in tar.getmembers():
                need((dst/row.name).resolve().is_relative_to(dst) and (row.isfile() or row.isdir()),"Unsafe target archive")
            tar.extractall(dst,filter="data")
        verified(dst,final,root)
        return read(dst,MANIFEST),p.digest((dst/report_path(final)).read_bytes())


def begin_integration(root):
    p.clean(root)
    m,_,pf,tf=validate(root)
    need(m["status"]=="draft" and m["phase"]=="ui-verified","UI must be verified before real integrations")
    verified(root)
    tracked(root,pf+tf+[f for f in (root/DIR).rglob("*") if f.is_file()])
    head=p.git(root,"rev-parse","HEAD")
    archived,receipt=snapshot(root,head,False)
    need(archived==m,"UI baseline commit mismatch")
    m["uiBaseline"]={"commit":head,"receiptSha256":receipt}
    m["phase"]="integration"
    p.atomic(root/MANIFEST,m)
    return m["uiBaseline"]


def check_baseline(root,m,descendant=None):
    base=m.get("uiBaseline")
    need(isinstance(base,dict) and p.sha_ok(base["commit"]) and isinstance(base["receiptSha256"],str),"Missing verified UI baseline")
    if descendant is not None:
        need(p.git(root,"merge-base","--is-ancestor",base["commit"],descendant,check=False).returncode==0,"UI baseline must precede application snapshot")
    old,r=snapshot(root,base["commit"],False)
    need(old["phase"]=="ui-verified" and old["version"]==m["version"] and old["prototype"]==m["prototype"] and old["platform"]==m["platform"] and r==base["receiptSha256"],"UI baseline mismatch")
    return base


def app_tag(v):
    return version.tag_name("app",v)


def resolve_app(root,v):
    ref="refs/tags/"+app_tag(v)
    need(p.git(root,"cat-file","-t",ref)=="tag","App tag must be annotated")
    sha=p.git(root,"rev-parse",ref+"^{commit}")
    data,_=snapshot(root,sha,True)
    need(data["status"]=="approved" and data["version"]==v and data["phase"]=="final-verified","App tag does not contain approved release")
    check_baseline(root,data,sha)
    return sha,data


def approve(root,confirmation):
    need(p.text(confirmation),"Explicit application approval required")
    p.clean(root)
    m,_,pf,tf=validate(root,True)
    need(m["phase"]=="final-verified","Final verification required")
    verified(root,True);check_baseline(root,m,p.git(root,"rev-parse","HEAD"))
    tracked(root,pf+tf+[f for f in (root/DIR).rglob("*") if f.is_file()])
    if m["base"] is not None:
        sha,_=resolve_app(root,m["base"]["version"])
        need(sha==m["base"]["commit"] and p.git(root,"merge-base","--is-ancestor",sha,"HEAD",check=False).returncode==0,"Wrong app base")
    ref=app_tag(m["version"])
    if p.git(root,"show-ref","--verify","--quiet","refs/tags/"+ref,check=False).returncode==0:
        sha,existing=resolve_app(root,m["version"])
        need(m==existing and not p.git(root,"diff",sha,"--",DIR,*m["productionPaths"],*m["testPaths"]),"App tag already exists; never overwrite")
        return {"version":m["version"],"commit":sha,"tag":ref}
    if m["status"]=="draft":
        before=(root/MANIFEST).read_bytes();head=p.git(root,"rev-parse","HEAD")
        m.update(status="approved",approval=confirmation)
        p.atomic(root/MANIFEST,m)
        try:p.git(root,"commit","--only","-m","Approve app v"+m["version"],"--",MANIFEST)
        except ValueError:
            if p.git(root,"rev-parse","HEAD")==head:(root/MANIFEST).write_bytes(before)
            raise
    else:need(m["approval"]==confirmation,"Use original approval to recover tag")
    head=p.git(root,"rev-parse","HEAD")
    archived,_=snapshot(root,head,True)
    need(archived==m,"Approved snapshot mismatch")
    p.git(root,"tag","-a",ref,head,"-m","Approved app v"+m["version"])
    return {"version":m["version"],"commit":head,"tag":ref}


def releases(root):
    result=[]
    for name in p.git(root,"tag","--list","app/v*").splitlines():
        v=name.removeprefix("app/v")
        sha,m=resolve_app(root,v)
        result.append({"version":v,"commit":sha,"tag":name,"prototype":m["prototype"]})
    return sorted(result,key=lambda x:version.parse(x["version"]))


def next_version(root,change,prototype_version=None):
    p.clean(root)
    m=read(root,MANIFEST)
    need(m["status"]=="approved","Finish and approve the current app version first")
    sha,_=resolve_app(root,m["version"])
    need(not p.git(root,"diff",sha,"--",DIR,*m["productionPaths"],*m["testPaths"]),"Current app differs from approved snapshot")
    known=[version.parse(x["version"]) for x in releases(root)]
    for x in p.git(root,"for-each-ref","--format=%(refname:short)","refs/heads/app/work/").splitlines():
        known.append(version.parse(x.removeprefix("app/work/v")))
    need(version.parse(m["version"])==max([version.parse(x["version"]) for x in releases(root)]),"Continue latest approved app version")
    new=version.next_version(".".join(map(str,max(known))),change)
    old=m["version"]
    if prototype_version and prototype_version!=m["prototype"]["version"]:
        pin,_,entries=approved_prototype(root,prototype_version)
    else:pin=None
    p.git(root,"switch","-c","app/work/v"+new)
    if pin:
        p.atomic(root/CONNECTIONS,initial_records(entries));p.atomic(root/MAPPING,[]);m["prototype"]=pin
    m.update(version=new,status="draft",phase="ui",approval=None,base={"version":old,"commit":sha},change=change,uiBaseline=None)
    p.atomic(root/MANIFEST,m)
    return m


def restore(root,v,destination):
    sha,_=resolve_app(root,v);dst=Path(destination).resolve()
    need(not dst.exists() and not dst.is_relative_to(root),"Restore only to new external worktree")
    p.git(root,"worktree","add","--detach",str(dst),sha)
    return {"version":v,"commit":sha,"path":str(dst)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--source-checkout",type=Path)
    s=parser.add_subparsers(dest="command",required=True)
    i=s.add_parser("init");i.add_argument("--prototype",required=True);i.add_argument("--platform",required=True);i.add_argument("--production",nargs="+",required=True);i.add_argument("--tests",nargs="+",required=True);i.add_argument("--request",required=True)
    s.add_parser("plan");s.add_parser("handoff");s.add_parser("status");s.add_parser("list");s.add_parser("begin-integration")
    m=s.add_parser("map-component");m.add_argument("id");m.add_argument("--compatibility-reason")
    for name in ("checklist-ui","checklist-final"):s.add_parser(name)
    for name in ("verify-ui","verify-final"):
        v=s.add_parser(name);v.add_argument("--coverage",type=Path,required=True);v.add_argument("--test-environment");v.add_argument("--timeout",type=int,default=600);v.add_argument("--test-command",nargs=argparse.REMAINDER,required=True)
    a=s.add_parser("approve");a.add_argument("--confirmation",required=True)
    n=s.add_parser("next");n.add_argument("change",choices=["major","minor","patch"]);n.add_argument("--prototype")
    r=s.add_parser("restore");r.add_argument("version");r.add_argument("--worktree",type=Path,required=True)
    args=parser.parse_args()
    try:
        root=p.project(args.project)
        for f in (root/DIR,root/MANIFEST,root/MAPPING,root/CONNECTIONS,root/EVIDENCE,root/UI_REPORT,root/FINAL_REPORT,root/log_path(False),root/log_path(True)):
            need(not f.is_symlink(),"Unsafe target metadata location")
        command=args.command
        if command=="init":out=init(root,args.prototype,args.platform,args.production,args.tests,args.request)
        elif command=="plan":out=component_plan(root,args.source_checkout)
        elif command=="handoff":out=handoff(root)
        elif command=="status":out=contextual(root)[0]
        elif command=="map-component":out=record_component(root,args.id,args.compatibility_reason,args.source_checkout)
        elif command.startswith("checklist-"):out=validate(root,command.endswith("final"))[1]
        elif command.startswith("verify-"):out=verify(root,command.endswith("final"),args.coverage.resolve(),args.test_command,args.test_environment,args.timeout)
        elif command=="begin-integration":out=begin_integration(root)
        elif command=="approve":out=approve(root,args.confirmation)
        elif command=="next":out=next_version(root,args.change,args.prototype)
        elif command=="restore":out=restore(root,args.version,args.worktree)
        else:out=releases(root)
        print(build.w.rendered(out),end="")
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:parser.error(str(exc))

if __name__=="__main__":main()
