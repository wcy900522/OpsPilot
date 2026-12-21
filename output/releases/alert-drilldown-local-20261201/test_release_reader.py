import secrets

from app.core.security import hash_password
from app.models.monitoring import MonitorAlert
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from test_ops_resource_access import _grant, _resource


def test_read_only_login_alert_and_resource_access(db, api_client):
    permissions = [Permission(code=code, name=code, resource=code.split(':')[0], action=code.split(':')[1])
                   for code in ('dashboard:view', 'alert:view', 'cloud_resource:view')]
    db.add(Role(name='Fixture viewer', code='viewer', permissions=permissions))
    password = secrets.token_urlsafe(25)
    reader = User(username='release-reader', password_hash=hash_password(password),
                  role='viewer', is_active=True, must_change_password=False)
    db.add(reader)
    db.flush()
    visible = _resource(db, 'fixture-visible')
    hidden = _resource(db, 'fixture-hidden')
    _grant(db, subject_type='user', subject_id=reader.id, resource_id=visible.id, permission='view')
    for severity, state in [('critical','active'), ('fatal','firing'), ('critical','closed'), ('warning','active')]:
        db.add(MonitorAlert(name='fixture', fingerprint=severity+state, severity=severity,
                            status=state, resource_id=visible.id))
    db.commit()
    login = api_client.post('/api/auth/login', json={'username':reader.username,'password':password})
    assert login.status_code == 200
    api_client.headers['Authorization'] = 'Bearer ' + login.json()['data']['access_token']
    profile = api_client.get('/api/auth/me').json()['data']
    assert set(profile['permissions']) == {p.code for p in permissions}
    summary = api_client.get('/api/dashboard/operations-summary').json()['data']['alerts']
    assert summary['active'] == 3 and summary['critical'] == 2
    params = {'status':'firing,active','severity':'critical,fatal','page_size':1}
    rows = []
    for page in (1, 2):
        result = api_client.get('/api/monitoring/alerts', params={**params,'page':page})
        assert result.status_code == 200
        records = result.json()['data']
        assert records['total'] == summary['critical']
        rows.extend(records['items'])
    assert {row['severity'] for row in rows} == {'critical','fatal'}
    assert all(row['resource_id'] == visible.id for row in rows)
    assert api_client.get(f'/api/cloud-resource-center/resources/{visible.id}').status_code == 200
    assert api_client.get(f'/api/cloud-resource-center/resources/{hidden.id}').status_code == 403
