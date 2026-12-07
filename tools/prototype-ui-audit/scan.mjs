import { existsSync, lstatSync, readFileSync, realpathSync } from 'node:fs';
import { dirname, extname, isAbsolute, relative, resolve, sep } from 'node:path';
import { parse } from '@babel/parser';
import traverseModule from '@babel/traverse';

const traverse = traverseModule.default ?? traverseModule;
const input = JSON.parse(readFileSync(0, 'utf8'));
const root = realpathSync(input.root);
const extensions = ['.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.mts', '.cts'];
const native = new Set(['button', 'input', 'select', 'textarea', 'dialog', 'table', 'progress', 'meter', 'details', 'summary']);
const roles = new Set(['button', 'checkbox', 'combobox', 'dialog', 'grid', 'listbox', 'menu', 'progressbar', 'radio', 'slider', 'spinbutton', 'switch', 'tab', 'table', 'textbox']);
const modules = new Map();
const vendor = new Map(Object.entries(input.vendor).map(([file, id]) => [resolve(root, file), id]));
const simulation = new Set(input.simulation.map(file => resolve(root, file)));

function inside(file) {
  const path = relative(root, file);
  return path !== '..' && !path.startsWith('..' + sep) && !isAbsolute(path);
}

function projectPath(file) {
  return relative(root, file).split(sep).join('/');
}

function localImport(importer, specifier) {
  if (!specifier) return null;
  if (specifier.startsWith('/')) throw new Error('Use a relative path for local UI modules: ' + specifier);
  if (!specifier.startsWith('.')) return null;
  const initial = resolve(dirname(importer), specifier);
  if (!inside(initial)) throw new Error('UI import escapes the prototype: ' + specifier);
  const candidates = [initial, ...extensions.map(ext => initial + ext), ...extensions.map(ext => resolve(initial, 'index' + ext))];
  const file = candidates.find(path => existsSync(path) && lstatSync(path).isFile());
  if (!file || !extensions.includes(extname(file))) return null;
  if (!inside(realpathSync(file))) throw new Error('UI import resolves outside the prototype: ' + specifier);
  return file;
}

function imported(scope, name) {
  const binding = scope.getBinding(name)?.path;
  if (!binding || !binding.parentPath?.isImportDeclaration() || binding.node.importKind === 'type' ||
      binding.parentPath.node.importKind === 'type') return null;
  return {
    source: binding.parentPath.node.source.value,
    type: binding.node.type,
    imported: binding.node.imported?.name
  };
}

function componentSource(scope, node) {
  if (node.type === 'JSXIdentifier' && /^[a-z]/.test(node.name)) return;
  if (node.type === 'Identifier' || node.type === 'JSXIdentifier') return imported(scope, node.name)?.source;
  if (['MemberExpression', 'JSXMemberExpression'].includes(node.type) && !node.computed &&
      ['Identifier', 'JSXIdentifier'].includes(node.object.type)) {
    const binding = imported(scope, node.object.name);
    if (binding?.type === 'ImportNamespaceSpecifier' || binding?.type === 'ImportDefaultSpecifier') return binding.source;
  }
}

function elementFactory(scope, node, alias = true) {
  if (node.type === 'MemberExpression' && !node.computed && node.object.type === 'Identifier' && node.property.name === 'createElement') {
    return imported(scope, node.object.name)?.source === 'react';
  }
  if (node.type !== 'Identifier') return false;
  const entry = imported(scope, node.name);
  if (entry?.source === 'react' && entry.imported === 'createElement') return true;
  if (['react/jsx-runtime', 'react/jsx-dev-runtime'].includes(entry?.source) &&
      ['jsx', 'jsxs', 'jsxDEV'].includes(entry.imported)) return true;
  const binding = scope.getBinding(node.name);
  return alias && binding?.constant && binding.path.isVariableDeclarator() && binding.path.node.init &&
    elementFactory(binding.path.scope, binding.path.node.init, false);
}

function literal(node) {
  if (node?.type === 'StringLiteral') return node.value;
  if (node?.type === 'JSXExpressionContainer') return literal(node.expression);
}

function scan(file) {
  if (modules.has(file) || vendor.has(file) || simulation.has(file)) return;
  const info = { imports: new Set(), uses: new Set(), controls: [] };
  modules.set(file, info);
  const ext = extname(file);
  const ast = parse(readFileSync(file, 'utf8'), {
    sourceType: 'unambiguous',
    plugins: [...(ext === '.ts' || ext === '.mts' || ext === '.cts' ? [] : ['jsx']),
      ...(['.ts', '.tsx', '.mts', '.cts'].includes(ext) ? ['typescript'] : [])]
  });
  function follow(specifier) {
    const dest = localImport(file, specifier);
    if (dest) info.imports.add(dest);
    return dest;
  }
  function render(scope, node, role, line) {
    const binding = componentSource(scope, node);
    const dest = binding && follow(binding);
    const component = vendor.get(dest);
    if (component) {
      info.uses.add(component);
      return;
    }
    if (binding && !dest && !binding.startsWith('.') && !['react', '@design-core/simulation'].includes(binding)) {
      info.controls.push({ control: 'external:' + binding, line });
      return;
    }
    const tag = node.type === 'JSXIdentifier' ? node.name : literal(node);
    const control = native.has(tag) ? tag : roles.has(role) ? 'role:' + role : null;
    if (control) info.controls.push({ control, line });
  }
  traverse(ast, {
    ImportDeclaration(path) {
      if (path.node.importKind !== 'type') follow(path.node.source.value);
    },
    ExportNamedDeclaration(path) {
      if (path.node.exportKind !== 'type') follow(path.node.source?.value);
    },
    ExportAllDeclaration(path) {
      if (path.node.exportKind !== 'type') follow(path.node.source.value);
    },
    ImportExpression(path) { follow(literal(path.node.source)); },
    JSXOpeningElement(path) {
      const { name, attributes, loc } = path.node;
      const role = attributes.find(attr => attr.type === 'JSXAttribute' && attr.name.name === 'role');
      render(path.scope, name, literal(role?.value), loc.start.line);
    },
    CallExpression(path) {
      const { callee, arguments: args, loc } = path.node;
      if (callee.type === 'Import') follow(literal(args[0]));
      if (!args.length || !elementFactory(path.scope, callee)) return;
      const role = args[1]?.type === 'ObjectExpression' && args[1].properties.find(prop => prop.type === 'ObjectProperty' &&
        (prop.key.name === 'role' || prop.key.value === 'role'));
      render(path.scope, args[0], literal(role?.value), loc.start.line);
    }
  });
  for (const child of info.imports) scan(child);
}

function closure(file, visited = new Set()) {
  const module = modules.get(file);
  if (!module || visited.has(file)) return visited;
  visited.add(file);
  for (const child of module.imports) closure(child, visited);
  return visited;
}

try {
  const entry = resolve(root, input.entry);
  scan(entry);
  const useIn = files => [...new Set([...files].flatMap(file => [...modules.get(file).uses]))].sort();
  const screens = {};
  for (const [id, refs] of Object.entries(input.screens)) {
    const reachable = new Set();
    for (const ref of refs) closure(resolve(root, ref), reachable);
    screens[id] = {
      missing: refs.filter(ref => !modules.has(resolve(root, ref))),
      uses: useIn(reachable)
    };
  }
  process.stdout.write(JSON.stringify({
    used: useIn(modules.keys()), screens,
    controls: [...modules].flatMap(([file, info]) => info.controls.map(control => ({ ...control, file: projectPath(file) })))
  }));
} catch (error) {
  process.stderr.write(String(error.message));
  process.exitCode = 1;
}
