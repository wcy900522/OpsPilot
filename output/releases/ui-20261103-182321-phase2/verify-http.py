from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,re,http.client,threading,time
from urllib.parse import urlsplit
root=Path('/work/my_cmdb/cloudcmdb')
release=json.loads(Path(__file__).with_name('release.json').read_text())
evidence=root/'output/releases'/release['release_id']
backup=Path(release['backup_directory'])
manifest=json.loads((backup/'released-sha256.json').read_text())
base=release['public_url'].rstrip('/')
origin=urlsplit(base)
local=threading.local()
network_retries=[]
def get(path):
    for attempt in range(3):
        try:
            if not getattr(local,'connection',None):local.connection=http.client.HTTPConnection(origin.hostname,origin.port or 80,timeout=10)
            local.connection.request('GET',path,headers={'Host':origin.netloc,'Connection':'keep-alive'})
            response=local.connection.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        except (OSError,http.client.HTTPException) as error:
            network_retries.append({'path':path,'attempt':attempt+1,'error':type(error).__name__})
            if getattr(local,'connection',None):local.connection.close()
            local.connection=None
            if attempt==2:return 0,{},b''
            time.sleep(.3)
checks=[]
for path in ['/', '/login', '/dashboard', '/cmdb/resources', '/finops/overview', '/kubernetes/overview', '/cloud-resource-center/resources', '/cloud-resource-center/ecs', '/cloud-resource-center/rds', '/cloud-resource-center/redis', '/cloud-resource-center/oss', '/cloud-resource-center/lb', '/cloud-resource-center/vpc', '/cloud-resource-center/eip', '/cloud-resource-center/dns', '/cloud-resource-center/kubernetes', '/cloud-resource-center/security-groups', '/cloud-resource-center/disks', '/cloud-resource-center/snapshots', '/cloud-resource-center/images', '/cloud-resource-center/tasks', '/cloud-resource-center/operations', '/cloud-resource-center/events', '/cloud-resource-center/history', '/cloud-resource-center/providers', '/cloud-resource-center/tags', '/applications', '/applications/environments']:
    status,headers,data=get(path)
    checks.append({'path':path,'status':status,'expected':200,'hash_matches':hashlib.sha256(data).hexdigest()==release['released_index_sha256'],'cache_control':headers.get('Cache-Control')})
for path,expected in [('/api/health/ready', 200), ('/api/auth/me', 401), ('/api/dashboard/task-activity', 401), ('/api/dashboard/operations-summary', 401), ('/api/cloud-resource-center/resources', 401), ('/api/cloud-resource-center/tasks', 401), ('/api/cloud-resource-center/operations', 401), ('/api/cloud-resource-center/events', 401), ('/api/cloud-resource-center/history', 401), ('/api/cloud-resource-center/providers', 401), ('/api/cloud-resource-center/tags', 401), ('/api/applications', 401), ('/api/applications/environments', 401)]:
    status,headers,data=get(path)
    item={'path':path,'status':status,'expected':expected}
    if path.endswith('/ready'):item['ready']=json.loads(data).get('data',{}).get('status')=='healthy'
    checks.append(item)
def asset(item):
    path,digest=item
    status,headers,data=get('/'+path)
    return {'path':path,'status':status,'hash_matches':hashlib.sha256(data).hexdigest()==digest,'content_type':headers.get('Content-Type','')}
with ThreadPoolExecutor(max_workers=4) as pool:assets=list(pool.map(asset,[(path,digest) for path,digest in manifest.items() if path!='index.html']))
old_index=(backup/'frontend-dist-before/index.html').read_text()
old_entry=re.search(r'src="(/assets/[^"]+\.js)"',old_index).group(1)
status,headers,data=get(old_entry)
old_hash=json.loads((backup/'before-sha256.json').read_text())[old_entry.lstrip('/')]
checks.append({'path':old_entry,'status':status,'expected':200,'old_entry_retained':hashlib.sha256(data).hexdigest()==old_hash})
passed=all(c['status']==c['expected'] and c.get('hash_matches',True) and c.get('ready',True) and c.get('old_entry_retained',True) for c in checks) and all(a['status']==200 and a['hash_matches'] and 'text/html' not in a['content_type'] for a in assets)
result={'release_id':release['release_id'],'passed':passed,'network_retries':network_retries,'checks':checks,'asset_count':len(assets),'asset_failures':[a for a in assets if a['status']!=200 or not a['hash_matches'] or 'text/html' in a['content_type']]}
(evidence/'http-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(0 if passed else 1)
