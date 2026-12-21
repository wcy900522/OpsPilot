from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,re,urllib.request,urllib.error
root=Path('/work/my_cmdb/cloudcmdb')
release=json.loads((root/'output/releases/latest-ui-release.json').read_text())
evidence=root/'output/releases'/release['release_id']
backup=Path(release['backup_directory'])
manifest=json.loads((backup/'released-sha256.json').read_text())
base=release['public_url'].rstrip('/')
def get(path):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(base+path,timeout=15) as response:return response.status,dict(response.headers),response.read()
    except urllib.error.HTTPError as error:return error.code,dict(error.headers),error.read()
checks=[]
for path in ['/','/login','/dashboard','/cmdb/resources','/finops/overview','/kubernetes/overview']:
    status,headers,data=get(path)
    checks.append({'path':path,'status':status,'expected':200,'hash_matches':hashlib.sha256(data).hexdigest()==release['released_index_sha256'],'cache_control':headers.get('Cache-Control')})
for path,expected in [('/api/health/ready',200),('/api/auth/me',401),('/api/dashboard/task-activity',401),('/api/dashboard/operations-summary',401)]:
    status,headers,data=get(path)
    item={'path':path,'status':status,'expected':expected}
    if path.endswith('/ready'):item['ready']=json.loads(data).get('data',{}).get('status')=='healthy'
    checks.append(item)
def asset(item):
    path,digest=item
    status,headers,data=get('/'+path)
    return {'path':path,'status':status,'hash_matches':hashlib.sha256(data).hexdigest()==digest,'content_type':headers.get('Content-Type','')}
with ThreadPoolExecutor(max_workers=8) as pool:assets=list(pool.map(asset,[(path,digest) for path,digest in manifest.items() if path!='index.html']))
old_index=(backup/'frontend-dist-before/index.html').read_text()
old_entry=re.search(r'src="(/assets/[^"]+\.js)"',old_index).group(1)
status,headers,data=get(old_entry)
old_hash=json.loads((backup/'before-sha256.json').read_text())[old_entry.lstrip('/')]
checks.append({'path':old_entry,'status':status,'expected':200,'old_entry_retained':hashlib.sha256(data).hexdigest()==old_hash})
passed=all(c['status']==c['expected'] and c.get('hash_matches',True) and c.get('ready',True) and c.get('old_entry_retained',True) for c in checks) and all(a['status']==200 and a['hash_matches'] and 'text/html' not in a['content_type'] for a in assets)
result={'release_id':release['release_id'],'passed':passed,'checks':checks,'asset_count':len(assets),'asset_failures':[a for a in assets if a['status']!=200 or not a['hash_matches'] or 'text/html' in a['content_type']]}
(evidence/'http-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(0 if passed else 1)
