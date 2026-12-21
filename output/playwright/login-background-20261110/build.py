"""Build an immutable UI candidate without changing the live frontend."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
SOURCE = Path('/tmp/ich-login-background-20261110-release-source')
BUILD = Path('/tmp/ich-login-background-20261110-release-build')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    assert not SOURCE.exists() and not BUILD.exists(), 'Candidate already exists'
    SOURCE.mkdir()
    for name in ['src', 'public', 'index.html', 'vite.config.js', 'package.json', 'package-lock.json', '.env']:
        origin = ROOT / 'frontend' / name
        if not origin.exists():
            continue
        if origin.is_dir():
            shutil.copytree(origin, SOURCE / name)
        else:
            shutil.copy2(origin, SOURCE / name)
    frozen = {str(p.relative_to(SOURCE)): digest(p) for p in sorted(SOURCE.rglob('*')) if p.is_file()}
    (SOURCE / 'node_modules').symlink_to(ROOT / 'frontend/node_modules', target_is_directory=True)
    (HERE / 'build-source.json').write_text(json.dumps({
        'source_directory': str(SOURCE), 'build_directory': str(BUILD), 'sha256': frozen,
    }, indent=2) + '\n')
    env = {**os.environ, 'NODE_OPTIONS': '--max-old-space-size=896'}
    with (HERE / 'build.log').open('w') as log:
        completed = subprocess.run(['/usr/bin/time', '-v', '-o', str(HERE / 'build-resource.log'),
            'node', str(ROOT / 'frontend/node_modules/vite/bin/vite.js'), 'build',
            '--outDir', str(BUILD), '--emptyOutDir'], cwd=SOURCE, env=env,
            stdout=log, stderr=subprocess.STDOUT)
    assert completed.returncode == 0, 'Build failed; see build.log'
    print(json.dumps({'built': True, 'source_files': len(frozen),
        'files': sum(p.is_file() for p in BUILD.rglob('*')), 'index_sha256': digest(BUILD / 'index.html')}))
