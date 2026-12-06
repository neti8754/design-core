// Native DOM adaptation of the mcpcn AspectRatio contract (MIT).
export function createAspectRatio({ratio,className='',style,children=[],attributes={},onClick}={}) {
  const node=document.createElement('div');
  node.dataset.slot='aspect-ratio';
  node.className=['relative','aspect-(--ratio)',className].filter(Boolean).join(' ');
  if (style===undefined) node.style.setProperty('--ratio',String(ratio));
  else Object.assign(node.style,style);
  for (const [name,value] of Object.entries(attributes)) {
    if (value===null || value===undefined || value===false) continue;
    node.setAttribute(name,String(value));
  }
  for (const child of Array.isArray(children)?children:[children]) node.append(child);
  if (onClick) node.addEventListener('click',onClick);
  return node;
}
