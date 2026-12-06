// Test-only project fixture: these controls and named scenarios do not ship in the framework.
import React from 'react';
import { createRoot } from 'react-dom/client';
import { createSimulation, SimulationProvider, SimulationToolbar, useSimulation, useMockValue } from '../src/index.js';
import '../src/styles.css';
const h=React.createElement;
const binding = (id,kind) => ({id,kind,description:'Test fixture',realTarget:'Real interface',cleanBehavior:'Clean test UI'});
const store = createSimulation({
  bindings:[binding('name','data'),binding('role','permission'),binding('status','data'),binding('save','action')],
  initialData:{name:'Example',role:'reader'},
  scenarios:[{id:'admin',label:'מדמה מנהל',apply: data => ({...data,role:'admin'})}]
});
function ProjectControls(){
  const {store}=useSimulation();
  const value=useMockValue('name','');
  return h('div',null,
    h('label',null,'שם דמה',h('input',{value, onChange:e=>store.update(data=>({...data,name:e.target.value}))})),
    h('button',{type:'button',onClick:()=>store.runMock('save',async ({update})=>{
      update(data=>({...data,status:'loading'}));
      await new Promise(resolve=>setTimeout(resolve,400));
      update(data=>({...data,status:'success'}));
    })},'פעולה מדומה'));
}
function App(){
  const name=useMockValue('name','Clean');
  const role=useMockValue('role','guest');
  const status=useMockValue('status','idle');
  return h(React.Fragment,null,
    h('main',null,h('h1',null,'Fixture'),h('p',{id:'name'},name),h('p',{id:'role'},role),h('p',{id:'status'},status),
    h('button',{id:'real-local',onClick:e=>e.currentTarget.textContent='Clicked'},'App local')),
    h(SimulationToolbar,null,h(ProjectControls)));
}
createRoot(document.getElementById('root')).render(h(SimulationProvider,{store},h(App)));
