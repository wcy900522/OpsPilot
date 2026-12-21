from datetime import datetime, timedelta, timezone

from app.models.application import Application
from app.models.automation import AutomationExecution
from app.models.cloud_resource_center import CloudResourceOperation
from app.models.environment import Environment
from app.models.release_process import ReleaseProcess
from app.models.user import User
from app.services import dashboard_service


def test_failure_and_rollback_windows(db, api_client, auth_header, monkeypatch):
    end = datetime(2026, 11, 30, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return end

    monkeypatch.setattr(dashboard_service, 'datetime', Clock)
    admin = User(username='window-admin', password_hash='x', role='admin', is_active=True)
    db.add(admin); db.flush()
    app = Application(name='window', code='window', owner_id=admin.id)
    db.add(app); db.flush()
    env = Environment(application_id=app.id, name='test')
    db.add(env); db.flush()
    for i, (offset, status, rollback) in enumerate([
        (-86401,'failed','success'), (-86400,'failed','success'), (0,'failed','pending'),
        (1,'failed','success'), (-1,'success','success'), (-2,'success','none'),
    ]):
        when = end + timedelta(seconds=offset)
        db.add_all([
            CloudResourceOperation(operation='sample', status=status, created_at=when),
            AutomationExecution(execution_id=str(i), target_scope={}, status=status, created_at=when),
            ReleaseProcess(application_id=app.id, environment_id=env.id, created_by=admin.id,
                           status=status, rollback_status=rollback, release_type='standard', created_at=when),
        ])
    db.add(AutomationExecution(execution_id='deleted', target_scope={}, status='failed', created_at=end, is_deleted=True))
    db.commit()
    summary = dashboard_service.get_operations_summary(db)
    stamp = end.astimezone(timezone(timedelta(hours=8))).isoformat()
    headers = auth_header(admin)
    for path, query, count, old_count in [
        ('/api/cloud-resource-center/operations', {'status':'failed'}, summary['cloud_operations']['failed'], 4),
        ('/api/automation/executions', {'status':'failed'}, summary['automation']['failed'], 4),
        ('/api/releases/', {'status':'failed'}, summary['delivery']['failed'], 4),
        ('/api/releases/', {'rollback_triggered':'true'}, summary['delivery']['rollback'], 4),
    ]:
        def read(**params):
            response = api_client.get(path, params={**query, **params}, headers=headers)
            assert response.status_code == 200, response.text
            return response.json()['data']

        first, second = [read(observed_at=stamp, page=i, page_size=1) for i in (1, 2)]
        assert count == first['total'] == second['total'] == 2
        assert first['items'][0]['id'] != second['items'][0]['id']
        assert read()['total'] == old_count
        assert api_client.get(path, params={'observed_at':'2026-11-30T00:00:00'}, headers=headers).status_code == 422
