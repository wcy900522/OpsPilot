from pathlib import Path
from hashlib import sha256
from http.client import HTTPConnection
import json, os, shutil, tempfile, time

release = Path(__file__).resolve().parent
backup = Path('/work/my_cmdb/backups/login-flow-20261215')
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
def snapshot(root, name):
    with (backup / (name+'.sha256')).open('x') as output:
        for file in sorted(root.rglob('*')):
            if file.is_file():
                print(digest(file.read_bytes()), file.relative_to(root), sep='  ', file=output)
old = '58ccf64c69d4efb21aab405c50f539d68dd7c3b12795eeed24d45b84256db702'
healthy()
verify(digest(fetch('/')) == old == digest((live/'index.html').read_bytes()), 'baseline mismatch')
for name, count in [('viewer',126), ('candidate',16)]:
    evidence = json.loads((release/'evidence'/name/'checks.json').read_text())
    verify(evidence.get('passed') and len(evidence['screens']) == count and not evidence['errors'], name)
backup.mkdir(mode=0o700)
shutil.copytree(live,backup/'dist')
snapshot(backup/'dist','before')
snapshot(candidate,'candidate')
files = manifest('candidate')
verify(files['index.html']=='a3500a904f25a2374465450350f7457209e21935a264d5df4dd2ae379df5013c', 'candidate mismatch')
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
    for path in ['/','/dashboard','/cmdb/assets','/cmdb/accounts','/applications','/kubernetes/clusters','/monitoring/overview','/finops/billing','/cloud-resource-center/resources','/login']:
        verify(digest(fetch(path)) == files['index.html'],path)
    snapshot(live,'after')
    after = manifest('after')
    verify(all(after.get(k)==v for k,v in files.items()),'new assets')
    verify(all(after.get(k)==v for k,v in manifest('before').items() if k!='index.html'),'old assets')
    healthy()
except Exception:
    if digest((live/'index.html').read_bytes()) == files['index.html']:
        replace_index(backup/'dist')
    raise
print('production',files['index.html'],'healthy')
