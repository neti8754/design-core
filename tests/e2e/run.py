"""Actual browser integration in a disposable Git project. Run from a clean checkout."""
import argparse,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import prototype as p,target as t,component_build as b,skill_context as s
def run(source, demo):
    demo.mkdir(); p.git(demo,'init','-q');p.git(demo,'config','core.autocrlf','false');p.git(demo,'config','user.name','E2E fixture');p.git(demo,'config','user.email','e2e@example.invalid')
    def write(path,content):
        f=demo/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content)
    def js(path,data): write(path,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    def commit(message): p.git(demo,'add','.');p.git(demo,'commit','-qm',message)
    def copy(src,dst):
        f=demo/dst;f.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,f)
    def cover(cases,evidence):
        path=demo.parent/'coverage.json';path.write_text(json.dumps({k:{'result':'passed','evidence':[evidence]} for k in cases}));return path
    def install(directory):
        subprocess.run(['npm','ci','--no-audit','--no-fund'],cwd=demo/directory,check=True)
    p.clean(ROOT)
    h=p.git(ROOT,'rev-parse','HEAD')
    ident='mcpcn/aspect-ratio'; component=ROOT/'components'/ident
    plan=b.make_plan(ROOT,ident,'react',source);assert plan['decision']=='reuse'
    write('.gitignore','node_modules/\n')
    p.init(demo,'Isolated E2E fixture',h)
    m=p.manifest(demo)
    m['dependencies']['components']=[{'id':ident,'platform':'react','contractVersion':'1.0.0','implementationVersion':'1.0.0','commit':h,'sourceCommit':plan['source']['commit'],'corrections':plan['implementation']['applicableCorrections']}]
    m['entryPath']='prototype/src/main.js';m['screens']=[{'id':'preview','name':'Caption preview','states':['empty','filled'],'codeRefs':[m['entryPath']]}]
    m['flows']=[{'id':'edit','name':'Edit caption','steps':['Enter a caption','Save'], 'expected':'Caption can be edited and save state shown'}]
    js(p.MANIFEST,m)
    target='Browser localStorage in disposable origin'
    bindings=[{'id':'caption','kind':'data','description':'Example caption','realTarget':target,'cleanBehavior':'Empty caption'}, {'id':'save','kind':'action','description':'Fake save','realTarget':target,'cleanBehavior':'Disabled'}]
    js(p.BINDINGS,bindings)
    entries=[]
    for id,kind,desc,expected in [('caption','data','Caption','Empty or filled caption displayed'),('save','action','Save caption','Save operation connected in target'),('save-button','button','Save button','Button invokes save')]:
        d={'id':id,'kind':kind,'description':desc,'trigger':'User input or save','expected':expected,'states':['empty','filled'] if id=='caption' else ['ready or unavailable'],'errors':[],'prototypeBehavior':'mock','targetBehavior':'real','realTarget':target,'codeRefs':[m['entryPath']]}
        if kind=='button':d['invokes']=['save']
        else:d['bindingId']=id
        entries.append(d)
    js(p.CONNECTIONS,{'schemaVersion':'1.0.0','entries':entries,'noConnectionsReason':None})
    usage=p.components.initial();usage['implementations']={ident:'prototype/vendor/ratio'};usage['screens']={'preview':[ident]}
    usage['nativeExceptions']=[{'file':m['entryPath'],'control':tag,'reason':'Native control in an isolated integration fixture','userApproval':'Synthetic fixture exception'} for tag in ('input','button')]
    usage['simulationSource']='prototype/vendor/simulation'
    js(p.components.USAGE,usage)
    prefix=f'components/{ident}/implementations/react/src/'
    for file in p.git(ROOT,'ls-tree','-r','--name-only',h,'--',prefix).splitlines():
        out=demo/'prototype/vendor/ratio'/file.removeprefix(prefix);out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(p.components.git_blob(ROOT,h,file))
    copy(component/'contract/LICENSE','prototype/vendor/ratio/LICENSE')
    for file in ('index.js','store.js','styles.css'):
        out=demo/'prototype/vendor/simulation'/file;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(p.components.git_blob(ROOT,h,'simulation/src/'+file))
    pkg=json.loads((component/'implementations/react/src/package.json').read_text());pkg['scripts']={'test':'node tests/browser.mjs','dev':'node tests/browser.mjs prototype serve'};pkg['dependencies'].update({'react':'19.3.1','react-dom':'19.3.1'})
    # Reuse the locked dependency set; npm install updates root metadata for direct React dependencies.
    js('prototype/package.json',pkg);copy(component/'implementations/react/src/package-lock.json','prototype/package-lock.json')
    subprocess.run(['npm','install','--package-lock-only','--no-audit','--no-fund'],cwd=demo/'prototype',check=True);install('prototype')
    css='body{font:16px sans-serif;margin:12px}main{max-width:420px;margin:auto}input,button{font:inherit} [data-slot="aspect-ratio"]{background:#eee;display:grid;place-items:center}'
    write('prototype/src/style.css',css+(demo/'prototype/vendor/ratio/index.css').read_text()+(demo/'prototype/vendor/simulation/styles.css').read_text())
    write('prototype/src/main.js',"""import React from 'react';import {createRoot} from 'react-dom/client';
import {AspectRatio} from '../vendor/ratio/index.js';
import {SimulationProvider,SimulationToolbar,createSimulation,useSimulation,useMockValue} from '../vendor/simulation/index.js';
const h=React.createElement;
const bindings="""+json.dumps(bindings,ensure_ascii=False)+""";
const store=createSimulation({bindings,initialData:{caption:'התחלה'},scenarios:[{id:'example',label:'מלא דוגמה',apply:()=>({caption:'דוגמה'})}]});
function Screen(){
 const {enabled}=useSimulation(), caption=useMockValue('caption',''); // @dc-binding caption
 const [saved,setSaved]=React.useState(false);
 React.useEffect(()=>setSaved(false),[enabled,caption]);
 return h('main',null,h(AspectRatio,{ratio:16/9},caption),h('label',{htmlFor:'caption'},'כיתוב'),
 h('input',{id:'caption',value:caption,onChange:e=>store.update(d=>({...d,caption:e.target.value}))}),
 // @dc-binding save-button
 h('button',{disabled:!enabled,onClick:async()=>{await store.runMock('save',()=>true);setSaved(true);}},'שמירה'), // @dc-binding save
 h('div',{id:'status',role:'status'},enabled&&saved?'נשמר בסימולציה':''),h(SimulationToolbar));
}
createRoot(document.querySelector('#root')).render(h(SimulationProvider,{store},h(Screen)));
""")
    copy(ROOT/'tests/e2e/browser.mjs','prototype/tests/browser.mjs')
    assert s.status(demo)['prototype']['version']=='1.0.0'
    proto=p.verify(demo,cover(p.checklist(demo),'prototype/evidence/runtime.json'),['node','tests/browser.mjs']);commit('Verified fixture prototype')
    confirmation='Automated isolated E2E fixture approval; not actual user approval'
    approved=p.approve(demo,confirmation);assert s.status(demo)['prototype']['approvedSnapshot']['valid']
    t.init(demo,'1.0.0','web',['app/src'],['app/tests','app/package.json','app/package-lock.json'],'Isolated fixture native web target')
    for file in ('index.js','index.css'):copy(component/'implementations/web/src'/file,'app/src/ratio/'+file)
    copy(component/'contract/LICENSE','app/src/ratio/LICENSE')
    copy(component/'implementations/web/src/package.json','app/package.json');copy(component/'implementations/web/src/package-lock.json','app/package-lock.json');install('app')
    copy(ROOT/'tests/e2e/browser.mjs','app/tests/browser.mjs');write('app/src/style.css',css+(demo/'app/src/ratio/index.css').read_text())
    base="""import {createAspectRatio} from './ratio/index.js';
const main=document.createElement('main');document.querySelector('#root').append(main);
const preview=createAspectRatio({ratio:16/9});main.append(preview);
const label=document.createElement('label');label.htmlFor='caption';label.textContent='כיתוב';main.append(label);
const input=document.createElement('input');input.id='caption';main.append(input); // @dc-target caption
input.addEventListener('input',()=>preview.textContent=input.value);
const save=document.createElement('button');save.textContent='שמירה';main.append(save); // @dc-target save-button
const status=document.createElement('div');status.id='status';status.setAttribute('role','status');main.append(status);
"""
    write('app/src/main.js',base+'save.disabled=true; // @dc-target save @dc-unconnected\n')
    rows=t.read(demo,t.CONNECTIONS)
    for row in rows: row['uiRefs']=['app/src/main.js']
    js(t.CONNECTIONS,rows)
    t.record_component(demo,ident,source_checkout=source,work_root=ROOT)
    ui=t.verify(demo,False,cover(t.validate(demo)[1],'design-core-target/evidence/ui-runtime.json'),['node','app/tests/browser.mjs','ui']);commit('Verified native UI')
    t.begin_integration(demo)
    write('app/src/main.js',base+"""try { input.value=localStorage.getItem('dc-e2e-caption')??'';preview.textContent=input.value; } catch {status.textContent='שגיאת קריאה';}
save.addEventListener('click',()=>{try {localStorage.setItem('dc-e2e-caption',input.value);status.textContent='נשמר';}catch{status.textContent='שגיאת שמירה';}}); // @dc-target save
""")
    for row in rows:row.update(status='connected',implementationRefs=['app/src/main.js'])
    js(t.CONNECTIONS,rows)
    final=t.verify(demo,True,cover(t.validate(demo,True)[1],'design-core-target/evidence/final-runtime.json'),['node','app/tests/browser.mjs','final'],'Isolated Chromium localStorage origin; no user data')
    assert json.loads((demo/'prototype/evidence/runtime.json').read_text())['geometry']==json.loads((demo/'design-core-target/evidence/final-runtime.json').read_text())['geometry']
    commit('Verified real integration'); app=t.approve(demo,confirmation)
    assert s.status(demo)['application']['approvedSnapshot']['valid']
    restored=t.restore(demo,'1.0.0',demo.parent/(demo.name+'-restored-app'));assert restored['commit']==app['commit']
    restored_p=p.restore(demo,'1.0.0',demo.parent/(demo.name+'-restored-prototype'));assert restored_p['commit']==approved['commit']
    draft=p.next_draft(demo,'minor',worktree=demo.parent/(demo.name+'-prototype-next'));assert draft['version']=='1.1.0'
    assert t.next_version(demo,'patch')['version']=='1.0.1'
    print(json.dumps({'prototype':proto,'ui':ui,'final':final,'prototypeTag':approved['tag'],'appTag':app['tag'],'restored':True,'nextPrototype':draft['version'],'nextApp':'1.0.1'},indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source-checkout',type=Path,required=True);parser.add_argument('--keep-dir',type=Path);args=parser.parse_args()
    if args.keep_dir:
        run(args.source_checkout.resolve(),args.keep_dir.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix='design-core-e2e-') as temp:run(args.source_checkout.resolve(),Path(temp)/'project')
