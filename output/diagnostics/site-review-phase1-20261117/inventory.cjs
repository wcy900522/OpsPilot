const fs = require('fs');
const path = require('path');
const { parse } = require('../../../frontend/node_modules/@babel/parser');
const root = path.resolve(__dirname, '../../..');
const routeFile = path.join(root, 'frontend/src/router/index.ts');
const source = fs.readFileSync(routeFile, 'utf8');
const ast = parse(source, { sourceType: 'module', plugins: ['typescript'] });
const declarations = {};
const imports = {};
for (const stmt of ast.program.body) {
  if (stmt.type === 'ImportDeclaration') for (const spec of stmt.specifiers) imports[spec.local.name] = stmt.source.value;
  if (stmt.type === 'VariableDeclaration') for (const decl of stmt.declarations) declarations[decl.id.name] = decl.init;
}
function evaluate(node) {
  if (!node) return null;
  if (['StringLiteral', 'NumericLiteral', 'BooleanLiteral'].includes(node.type)) return node.value;
  if (node.type === 'NullLiteral') return null;
  if (node.type === 'ArrayExpression') return node.elements.map(evaluate);
  if (node.type === 'ObjectExpression') return Object.fromEntries(node.properties.filter(p => p.type === 'ObjectProperty').map(p => [p.key.name || p.key.value, evaluate(p.value)]));
  if (node.type === 'Identifier' && declarations[node.name]) return evaluate(declarations[node.name]);
  if (node.type === 'Identifier' && imports[node.name]) return imports[node.name];
  if (node.type === 'MemberExpression') return evaluate(node.object)?.[node.property.name];
  const text = source.slice(node.start, node.end);
  const imp = text.match(/import\(['"]([^'"]+)['"]\)/);
  return imp ? imp[1] : { dynamic: text };
}
const routes = [];
function walk(items, parent = '', ancestors = [], hiddenParent = false, permissions = []) {
  for (const item of items) {
    const full = (item.path.startsWith('/') ? item.path : `${parent}/${item.path}`).replace(/\/+/g, '/').replace(/\/$/, '') || '/';
    const meta = item.meta || {};
    const hidden = hiddenParent || meta.hidden === true;
    const ownPermissions = [...permissions, ...(meta.permissions || [])];
    routes.push({ path: full, name: item.name, title: meta.title, section: ancestors[0] || meta.title,
      component: item.component, redirect: item.redirect, hidden, leaf: !item.children,
      visibleLeaf: !item.children && !hidden && !!meta.title,
      meta, ancestors, permissions: ownPermissions });
    if (item.children) walk(item.children, full, meta.title ? [...ancestors, meta.title] : ancestors, hidden, ownPermissions);
  }
}
walk(evaluate(declarations.routes));
const sections = {};
for (const route of routes.filter(r => r.visibleLeaf)) {
  sections[route.section] ||= [];
  sections[route.section].push({ path: route.path, title: route.title, component: route.component });
}
function files(dir, ext) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(e => e.isDirectory() ? files(path.join(dir, e.name), ext) : e.name.endsWith(ext) ? [path.join(dir, e.name)] : []);
}
const viewFiles = files(path.join(root, 'frontend/src/views'), '.vue');
const frontFiles = ['.vue', '.js', '.ts'].flatMap(ext => files(path.join(root, 'frontend/src'), ext));
const contents = frontFiles.map(f => [f, fs.readFileSync(f, 'utf8')]);
const routed = new Set(routes.map(r => r.component).filter(c => typeof c === 'string').map(c => c.replace('@/', 'frontend/src/')));
const unrouted = viewFiles.map(f => path.relative(root, f)).filter(f => !routed.has(f)).map(f => ({
  file: f,
  references: contents.filter(([other, text]) => path.relative(root, other) !== f &&
    [...text.matchAll(/['"]([^'"]+\.vue)['"]/g)].some(match => {
      const spec = match[1];
      const resolved = spec.startsWith('@/') ? path.join(root, 'frontend/src', spec.slice(2))
        : spec.startsWith('.') ? path.resolve(path.dirname(other), spec) : '';
      return resolved === path.join(root, f);
    })).map(([other]) => path.relative(root, other)),
}));
const pages = viewFiles.map(file => {
  const text = fs.readFileSync(file, 'utf8');
  const script = text.match(/<script[^>]*>([\s\S]*?)<\/script>/)?.[1] || '';
  const imports = [...script.matchAll(/import\s+[^;\n]+?from\s+['"]([^'"]+)['"]/g)].map(m => m[1]);
  const calls = [...new Set([...script.matchAll(/\b(?:api|\w+Api)\.([A-Za-z_]\w*)\s*\(/g)].map(m => m[1]))];
  const tabs = [...text.matchAll(/<el-tab-pane\b[^>]*\blabel="([^"]+)"/g)].map(m => m[1]);
  const title = text.match(/<(?:PageHeader|ListWorkbench)[^>]*\btitle="([^"]+)"/)?.[1];
  return { file: path.relative(root, file), lines: text.split('\n').length, title, imports, calls, tabs,
    routed: routed.has(path.relative(root, file)) };
});
const duplicateNames = routes.filter(r => r.name && routes.filter(other => other.name === r.name).length > 1);
const duplicatePaths = routes.filter(r => r.leaf && routes.filter(other => other.leaf && other.path === r.path).length > 1);
const report = { counts: { routeRecords: routes.length, leafRoutes: routes.filter(r => r.leaf).length,
    visibleLeaves: routes.filter(r => r.visibleLeaf).length, visibleSections: Object.keys(sections).length,
    viewFiles: viewFiles.length, routedViewFiles: viewFiles.length - unrouted.length, unroutedViewFiles: unrouted.length,
    hiddenLeaves: routes.filter(r => r.leaf && r.hidden).length, redirects: routes.filter(r => r.redirect).length },
  sections, routes, pages, unrouted, duplicateNames, duplicatePaths };
fs.writeFileSync(path.join(__dirname, 'frontend-inventory.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify({ counts: report.counts, sections: Object.fromEntries(Object.entries(sections).map(([k,v]) => [k,v.length])),
  unrouted, duplicateNames, duplicatePaths }, null, 2));
