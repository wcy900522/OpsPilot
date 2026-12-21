"""Static API declaration inventory; never imports the application."""
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
API = ROOT / 'backend/app/api'
router_tree = ast.parse((API / 'router.py').read_text())
registered = defaultdict(set)
for node in ast.walk(router_tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'include_router' and node.args:
        arg = node.args[0]
        if isinstance(arg, ast.Attribute) and isinstance(arg.value, ast.Name):
            registered[arg.value.id].add(arg.attr)

rows = []
for file in sorted(API.glob('*.py')):
    if file.stem not in registered:
        continue
    source = file.read_text()
    tree = ast.parse(source)
    prefixes = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Name) and call.func.id == 'APIRouter':
                prefix = next((kw.value.value for kw in call.keywords if kw.arg == 'prefix' and isinstance(kw.value, ast.Constant)), '')
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        prefixes[target.id] = prefix
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute) or not isinstance(dec.func.value, ast.Name):
                continue
            router = dec.func.value.id
            method = dec.func.attr
            if router not in registered[file.stem] or method not in {'get','post','put','patch','delete','websocket','options','head'}:
                continue
            suffix = dec.args[0].value if dec.args and isinstance(dec.args[0], ast.Constant) else ast.get_source_segment(source, dec.args[0]) if dec.args else ''
            rows.append({'file': str(file.relative_to(ROOT)), 'line': node.lineno, 'router': router,
                         'method': method.upper(), 'path': prefixes.get(router, '') + suffix,
                         'function': node.name, 'compatibility': 'compat' in router or 'compat' in node.name})
counts = Counter(row['file'].rsplit('/',1)[1] for row in rows)
keys = Counter((row['method'],row['path']) for row in rows)
report = {'scope': 'Declarations in routers included by app/api/router.py; excludes main.py health and standalone websocket router',
          'total': len(rows), 'modules': dict(counts), 'compatibility_declarations': sum(row['compatibility'] for row in rows),
          'duplicate_method_paths': [{'method': method, 'path': path, 'count': count} for (method,path),count in keys.items() if count>1],
          'endpoints': rows}
(Path(__file__).parent / 'backend-inventory.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='endpoints'},ensure_ascii=False,indent=2))
