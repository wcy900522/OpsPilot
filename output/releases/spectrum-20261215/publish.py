from pathlib import Path
from hashlib import sha256
from http.client import HTTPConnection
import json, os, shutil, tempfile, time

release = Path(__file__).resolve().parent
backup = Path('/work/my_cmdb/backups/refinement-20261215')
live = Path('frontend/dist')
candidate = release / 'dist'
def digest(value):
    return sha256(value).hexdigest()
def verify(condition, message):
    if not condition:
        raise RuntimeError(message)
def fetch(path):
    connection = HTTPConnection('127.0.0.1', 80, timeout=10)
    try:
        connection.request('GET', path, headers={'Host':'129.211.221.190'})
        response = connection.getresponse()
        verify(response.status == 200, (path,response.status))
        return response.read()
    finally:
        connection.close()
def healthy():
    verify(json.loads(fetch('/api/health/ready'))['data']['status']=='healthy', 'API readiness')
def replace_index(root):
    with tempfile.NamedTemporaryFile(dir=live, delete=False) as target:
        target.write((root/'index.html').read_bytes())
        target.flush()
        os.fchmod(target.fileno(),0o644)
        os.fsync(target.fileno())
    os.replace(target.name, live/'index.html')
def manifest(name):
    return {line[66:]:line[:64] for line in (backup/(name+'.sha256')).read_text().splitlines()}
old = manifest('before')['index.html']
verify(old == '3c0b5ac270b0852f98febc7f4098752edb04267d39f6c14aa2567a52e92401e9', 'baseline mismatch')
files = manifest('candidate')
verify(files['index.html']=='ff7cf0803aa8a32081e452933dd4e4104bf362d43efbb878934041ab3b5343ff', 'candidate mismatch')
healthy()
verify(digest(fetch('/')) == old == digest((backup/'dist/index.html').read_bytes()), 'production changed')
copied = []
for name, fingerprint in files.items():
    verify(digest((candidate/name).read_bytes()) == fingerprint, name)
    if name=='index.html': continue
    target = live/name
    if not target.exists():
        verify(name.startswith('assets/'),name)
        with target.open('xb') as output:
            output.write((candidate/name).read_bytes())
            os.fchmod(output.fileno(),0o644)
        copied.append(name)
    verify(digest(target.read_bytes()) == fingerprint, name)
for name in copied:
    verify(digest(fetch('/'+name)) == files[name], name)
    time.sleep(.04)
print('assets verified', len(copied))
healthy()
verify(digest((live/'index.html').read_bytes()) == old, 'production changed')
replace_index(candidate)
try:
    for path in ['/','/dashboard','/cmdb/assets','/cmdb/accounts','/applications','/kubernetes/clusters','/monitoring/overview','/finops/overview','/knowledge/documents/2','/login']:
        verify(digest(fetch(path)) == files['index.html'],path)
    healthy()
except Exception:
    if digest((live/'index.html').read_bytes()) == files['index.html']:
        replace_index(backup/'dist')
    raise
print('production',files['index.html'],'healthy')
