"""Task trends distinguish unknown timestamps from real zero activity."""
from datetime import datetime, timedelta, timezone

from app.models.automation import AutomationExecution
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource_center import CloudResourceOperation, CloudResourceTask
from app.models.sync_task import SyncTask
from app.services.dashboard_activity_service import get_task_activity

NOW = datetime(2026, 11, 3, 16, 30, tzinfo=timezone.utc)


def test_zero_activity_has_no_success_rate(db):
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['completeness'] == 'complete'
    assert result['success_rate'] is None
    assert result['success'] == result['failed'] == 0
    assert all(p['value'] == 0 for s in result['series'] for p in s['points'])
    assert result['series'][0]['points'][-1]['bucket_end'] == NOW.isoformat()


def test_completion_time_not_creation_time_and_no_operation_double_count(db):
    db.add_all([
        CloudResourceTask(task_no='older-created', action='start', status='success', created_at=NOW-timedelta(days=2), ended_at=NOW-timedelta(minutes=35)),
        CloudResourceTask(task_no='outside-window', action='start', status='failed', created_at=NOW-timedelta(minutes=10), ended_at=NOW-timedelta(days=2)),
        CloudResourceOperation(operation='start',status='success',created_at=NOW-timedelta(minutes=30)),
        AutomationExecution(execution_id='failed',status='failed',target_scope={},created_at=NOW-timedelta(days=1),ended_at=NOW-timedelta(minutes=15)),
        AutomationExecution(execution_id='cancelled',status='cancelled',target_scope={},created_at=NOW-timedelta(minutes=15),ended_at=NOW),
        AutomationExecution(execution_id='running',status='running',target_scope={},created_at=NOW-timedelta(minutes=15)),
    ])
    db.flush()
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['success'] == result['failed'] == 1
    assert result['success_rate'] == 50.0
    assert result['series'][0]['points'][-2]['value'] == 1
    assert result['series'][2]['points'][-1]['value'] == 1


def test_missing_end_time_marks_partial_without_inventing_a_bucket(db):
    db.add(AutomationExecution(execution_id='missing',status='success',target_scope={},created_at=NOW-timedelta(minutes=10)))
    db.flush()
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['unclassified'] == 1
    assert result['completeness'] == 'partial'
    assert result['success_rate'] is None
    assert result['success'] == 0


def test_sync_is_separate_and_partial_is_classified(db):
    account = CloudAccount(name='trend-sync',cloud_type='aliyun',access_key='test',secret_key='test')
    db.add(account)
    db.flush()
    db.add_all([
        SyncTask(account_id=account.id,status='success',start_time=NOW-timedelta(hours=1),end_time=NOW-timedelta(minutes=30)),
        SyncTask(account_id=account.id,status='partial',start_time=NOW-timedelta(hours=1),end_time=NOW-timedelta(minutes=15)),
    ])
    db.flush()
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['success'] == 1
    assert sum(p['value'] for p in result['series'][1]['points']) == 1
    assert sum(p['value'] for p in result['series'][0]['points']) == 0
    assert result['partial'] == 1
    assert result['completed'] == 2
    assert result['unclassified'] == 0
    assert result['completeness'] == 'complete'
    assert result['success_rate'] == 50.0
    assert sum(p['value'] for p in result['series'][3]['points']) == 1


def test_task_activity_endpoint_enforces_dashboard_permission(api_client, db, auth_header):
    from app.models.user import User
    admin = User(username='trend-admin',password_hash='unused',role='admin',is_active=True)
    viewer = User(username='trend-viewer',password_hash='unused',role='viewer',is_active=True)
    db.add_all([admin,viewer])
    db.commit()
    assert api_client.get('/api/dashboard/task-activity').status_code == 401
    assert api_client.get('/api/dashboard/task-activity',headers=auth_header(viewer)).status_code == 403
    response = api_client.get('/api/dashboard/task-activity',headers=auth_header(admin))
    assert response.status_code == 200
    assert response.json()['data']['scope'] == 'dashboard_aggregate'
    assert response.json()['data']['success_rate'] is None
    assert api_client.get('/api/dashboard/task-activity?hours=1000',headers=auth_header(admin)).status_code == 422


def test_all_partial_window_is_complete_with_zero_success_rate(db):
    db.add_all([
        CloudResourceTask(task_no='partial-cloud', action='start', status='partial',
                          created_at=NOW-timedelta(days=2), ended_at=NOW-timedelta(minutes=5)),
        AutomationExecution(execution_id='partial-auto', status='partial', target_scope={},
                            created_at=NOW-timedelta(days=2), ended_at=NOW-timedelta(minutes=10)),
        CloudResourceTask(task_no='partial-outside', action='stop', status='partial',
                          created_at=NOW-timedelta(minutes=5), ended_at=NOW-timedelta(days=2)),
    ])
    db.flush()
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['partial'] == result['completed'] == 2
    assert result['completeness'] == 'complete'
    assert result['unclassified'] == result['success'] == result['failed'] == 0
    assert result['success_rate'] == 0.0
    series = next(s for s in result['series'] if s['key'] == 'partial_tasks')
    assert sum(p['value'] for p in series['points']) == 2
    assert series['points'][-1]['value'] == 2


def test_partial_without_completion_time_is_not_assigned_an_hour(db):
    db.add(CloudResourceTask(task_no='partial-undated', action='start', status='partial',
                            created_at=NOW-timedelta(minutes=5)))
    db.flush()
    result = get_task_activity(db, hours=6, now=NOW)
    assert result['partial'] == result['completed'] == 0
    assert result['unclassified'] == 1
    assert result['completeness'] == 'partial'
    assert all(p['value'] == 0 for s in result['series'] for p in s['points'])
