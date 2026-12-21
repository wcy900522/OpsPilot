"""Compile the theme patch against an already deployed frontend build."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIVE = ROOT / 'frontend/dist'
BUILD = Path('/tmp') / f'{HERE.name}-dist'
LATEST = HERE.parent / 'latest-ui-release.json'
STYLES = ROOT / 'frontend/src/styles'
ESBUILD = ROOT / 'frontend/node_modules/.bin/esbuild'


def digest(data):
    return hashlib.sha256(data).hexdigest()


previous = json.loads(LATEST.read_text())
assert previous['release_id'] == 'domain-form-layout-20261118'
index = (LIVE / 'index.html').read_bytes()
assert digest(index) == previous['released_index_sha256']
assert index.count(b'</head>') == 1
assert b'/assets/semantic-colors-' not in index

source = STYLES / 'semantic-colors.css'
compiled = subprocess.check_output([ESBUILD, source, '--minify'])
combined = subprocess.check_output([ESBUILD, STYLES / 'index.css', '--bundle', '--minify', '--log-level=error'])
assert b'--ops-tag-tone' in combined and b'--el-color-success-light-9' in compiled
filename = f'assets/semantic-colors-{digest(compiled)[:16]}.css'
link = f'    <link rel="stylesheet" href="/{filename}">\n'.encode()

BUILD.mkdir()
for name in previous['candidate_manifest']:
    if name == 'index.html':
        continue
    path = BUILD / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(LIVE / name)
(BUILD / filename).write_bytes(compiled)
(BUILD / 'index.html').write_bytes(index.replace(b'</head>', link + b'</head>'))
(HERE / 'build.json').write_text(json.dumps({
    'mode': 'css-only', 'base_release': previous['release_id'], 'stylesheet': filename,
    'source_sha256': digest(source.read_bytes()), 'compiled_sha256': digest(compiled),
}, indent=2) + '\n')
print(f'Compiled {filename} and validated the shared CSS entry')
