from datetime import datetime, timedelta, timezone

from app.models.cloud_account import CloudAccount
from app.models.sync_task import SyncTask
from app.services import dashboard_service, sync_task_service


def test_sync_window_agrees_with_dashboard_and_pagination(db, monkeypatch):
    end = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return end

    monkeypatch.setattr(dashboard_service, 'datetime', Clock)
    a, b = [CloudAccount(name=n, cloud_type='aliyun', access_key='sample', secret_key='sample')
            for n in ['sample-a', 'sample-b']]
    db.add_all([a, b]); db.flush()
    for account, status, seconds in [(a,'failed',-86401),(a,'failed',-86400),
                                     (a,'failed',0),(a,'failed',1),(a,'success',-1),
                                     (b,'failed',-30)]:
        db.add(SyncTask(account_id=account.id,status=status,start_time=end+timedelta(seconds=seconds)))
    db.flush()
    summary = dashboard_service.get_operations_summary(db)
    window = datetime.fromisoformat(summary['observed_at']).astimezone(timezone(timedelta(hours=8)))
    read = sync_task_service.list_sync_tasks
    assert summary['cloud_sync']['failed'] == read(db,status='failed',observed_at=window).total == 3
    first, second = [read(db,account_id=a.id,status='failed',observed_at=window,page=i,page_size=1) for i in [1,2]]
    assert first.total == second.total == 2
    assert first.items[0].id != second.items[0].id
    assert read(db).total == 6
    assert read(db,status='unknown',observed_at=window).total == 0
