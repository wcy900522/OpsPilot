"""Publish the verified query-only backend change while retaining frontend assets."""
from datetime import datetime, timezone
import hashlib, http.client, json, os, shutil, subprocess, sys, tarfile, time
from pathlib import Path
import xml.etree.ElementTree as ET

root=Path('/work/my_cmdb/cloudcmdb')
name='unreported-resource-exclusion-20261209'
out=root/'output/releases'/name
backup=root.parent/'backups'/name
latest=out.parent/'latest-ui-release.json'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before=json.loads((out/'source-before.json').read_text())
changed=[*before,'backend/app/services/resource_visibility.py']

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.'+path.name+'.next')
    tmp.write_bytes(data);os.replace(tmp,path)

def get(path,status=200):
    connection=http.client.HTTPConnection('127.0.0.1',80,timeout=8)
    try:
        connection.request('GET',path,headers={'Host':'129.211.221.190','Cache-Control':'no-cache'})
        response=connection.getresponse();body=response.read()
        assert response.status==status,(path,response.status)
        return body
    finally: connection.close()

def ready():
    for attempt in range(25):
        try:
            if json.loads(get('/api/health/ready'))['data']['status']=='healthy': return
        except Exception: pass
        time.sleep(2)
    raise RuntimeError('API did not become healthy')

def prepare():
    previous=json.loads(latest.read_text())
    assert latest.read_bytes()==(backup/'previous-release.json').read_bytes()
    assert previous['release_id']=='resource-status-visible-20261208'
    assert previous['deployment_complete']
    live=Path(previous['live_directory'])
    for path,digest in previous['candidate_manifest'].items(): assert sha(live/path)==digest,path
    assert hashlib.sha256(get('/')).hexdigest()==previous['released_index_sha256']
    assert json.loads(get('/api/health/ready'))['data']['status']=='healthy'
    suites=list(ET.parse(out/'backend-tests.xml').getroot().iter('testsuite'))
    assert suites and all(int(s.attrib.get('errors',0))==int(s.attrib.get('failures',0))==0 for s in suites)
    for path,digest in before.items(): assert sha(backup/'source-before'/path)==digest,path
    after={path:sha(root/path) for path in changed}
    for path in changed:
        target=out/'source-after'/path;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/path,target)
    write(backup/'frontend-dist-before/index.html',(live/'index.html').read_bytes())
    with tarfile.open(out/'backend-source.tar.gz','w:gz') as archive:
        for path in changed: archive.add(root/path,arcname=path)
    record={**previous,'release_id':name,'previous_release_id':previous['release_id'],
        'frontend_asset_release':previous['release_id'],'deployment_complete':False,
        'prepared_at':datetime.now(timezone.utc).isoformat(),'published_at':None,
        'before_index_sha256':previous['released_index_sha256'],
        'backup_directory':str(backup),'changed_sources':changed,
        'source_sha256':{**previous['source_sha256'],**after},'backend_source_sha256':after,
        'archives':{'backend-source.tar.gz':sha(out/'backend-source.tar.gz')},
        'verification':{'backend_tests_passed':sum(int(s.attrib['tests']) for s in suites),'production_database':'read_only','inventory':json.loads((out/'inventory-verification.json').read_text()),'browser_api_data':'synthetic'},
        'database_schema_changed':False,'raw_inventory_modified':False,'frontend_rebuilt':False,
        'display_scope':{'excluded_states':['Unreported','null','empty','spaces'],'applies_to_future_inventory':True,'operational_only_rule_retained':True},
        'rollback':{'source_before':str(backup/'source-before'),'previous_manifest':str(backup/'previous-release.json'),'requires_api_and_scheduler_restart':True},
    }
    for key in ['rollback_rehearsal','verified_at','backend_tests']: record.pop(key,None)
    write(out/'candidate.json',(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode())
    print(json.dumps({'prepared':name,'changed_files':len(after),'tests':record['verification']['backend_tests_passed'],'frontend_index_unchanged':True}))

def publish():
    record=json.loads((out/'candidate.json').read_text())
    assert latest.read_bytes()==(backup/'previous-release.json').read_bytes()
    for path,digest in record['backend_source_sha256'].items(): assert sha(root/path)==digest,path
    subprocess.run(['env','PYTHONPATH=.','venv/release-20261102/bin/python','/tmp/opspilot-build-69f03af-dIwmlYgN/check_queues.py'],cwd=root/'backend',check=True)
    subprocess.run(['systemctl','restart','infracontrolhub-api.service','infracontrolhub-scheduler.service'],check=True)
    ready()
    subprocess.run(['env','PYTHONPATH=.','venv/release-20261102/bin/python','/tmp/unreported-resource-exclusion-20261209/verify_inventory.py'],cwd=root/'backend',check=True)
    for route in ['/','/cmdb/assets','/cmdb/resources','/cloud-resource-center/resources','/cloud-resource-center/product-catalog']:
        assert hashlib.sha256(get(route)).hexdigest()==record['released_index_sha256'],route
    for route in ['/api/resources','/api/resources/filters','/api/cloud-resource-center/resources','/api/dashboard/summary']:
        get(route,401)
    subprocess.run(['systemctl','is-active','--quiet','infracontrolhub-api.service','infracontrolhub-scheduler.service'],check=True)
    record['deployment_complete']=True;record['published_at']=datetime.now(timezone.utc).isoformat()
    record['verification'].update(api_ready=True,scheduler_active=True,http_routes_verified=True,anonymous_401_verified=True,inventory=json.loads((out/'inventory-verification.json').read_text()))
    data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode()
    write(out/'release.json',data);write(latest,data)
    print(json.dumps({'published':name,'api_ready':True,'scheduler_active':True}))

if __name__=='__main__': {'prepare':prepare,'publish':publish}[sys.argv[1]]()
