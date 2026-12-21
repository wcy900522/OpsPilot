"""Check or atomically roll back this frontend release; retain all static assets."""
from pathlib import Path
import argparse,hashlib,json,os,shutil
parser=argparse.ArgumentParser()
parser.add_argument('--apply',action='store_true')
args=parser.parse_args()
release=json.loads(Path(__file__).with_name('release.json').read_text())
live=Path(release['live_directory'])
backup=Path(release['backup_directory'])
old=json.loads((backup/'before-sha256.json').read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert digest(live/'index.html')==release['released_index_sha256'],'Live version changed; refusing to overwrite'
assert digest(backup/'frontend-dist-before/index.html')==release['before_index_sha256'],'Backup entry checksum mismatch'
for path,expected in old.items():
    if path!='index.html':assert digest(live/path)==expected,f'Old asset unavailable: {path}'
if args.apply:
    temporary=live/'index.html.rollback-next'
    shutil.copy2(backup/'frontend-dist-before/index.html',temporary)
    with temporary.open('rb') as stream:os.fsync(stream.fileno())
    os.replace(temporary,live/'index.html')
    print('Frontend index rolled back; both versions of static assets retained.')
else:
    print('Rollback prerequisites verified; no live files changed. Use --apply to switch the entry.')
