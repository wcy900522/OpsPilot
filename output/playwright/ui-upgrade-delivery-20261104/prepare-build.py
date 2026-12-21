"""Freeze this stage's sources without publishing unfinished later stages."""
import hashlib
import json
import shutil
from pathlib import Path

root = Path('/work/my_cmdb/cloudcmdb')
evidence = Path(__file__).resolve().parent
source = root / 'frontend'
snapshot = Path('/tmp/ich-ui-delivery-20261105-source')
if snapshot.exists():
    raise SystemExit('Source snapshot already exists; use a new snapshot for new changes.')
shutil.copytree(source, snapshot, ignore=shutil.ignore_patterns('node_modules', 'dist', 'dist.*', '.env*'))
(snapshot / 'node_modules').symlink_to(source / 'node_modules', target_is_directory=True)

# These pending migrations predate this continuation. Keep their code in the
# workspace for the next batch, but build this release with their phase-2 source.
baseline = root / 'output/playwright/ui-upgrade-all-20261103/before'
excluded = []
for group in ['automation', 'log-center', 'system']:
    for previous in sorted((baseline / 'views' / group).glob('*.vue')):
        destination = snapshot / 'src/views' / group / previous.name
        shutil.copy2(previous, destination)
        excluded.append(str(destination.relative_to(snapshot)))

manifest = {
    str(path.relative_to(snapshot)): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(snapshot.rglob('*'))
    if path.is_file() and 'node_modules' not in path.parts
}
(evidence / 'build-source.json').write_text(json.dumps({
    'source_directory': str(snapshot),
    'build_directory': '/tmp/ich-ui-delivery-20261105-build',
    'pending_pages_restored_to_phase2': excluded,
    'sha256': manifest,
}, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'source': str(snapshot), 'source_files': len(manifest), 'excluded_pending_pages': len(excluded)}))
