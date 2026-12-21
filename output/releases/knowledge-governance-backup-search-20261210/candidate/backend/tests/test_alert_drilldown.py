"""Known sample records only; db is pytest's transactional SQLite fixture."""
from app.api.monitoring import list_alerts
from app.models.monitoring import MonitorAlert


def test_activity_drilldown_counts_before_pagination(db):
    for i, (status, severity, deleted) in enumerate([
        ('active', 'critical', False), ('firing', 'warning', False),
        ('resolved', 'warning', False), ('active', 'critical', True),
    ]):
        db.add(MonitorAlert(fingerprint=f'test-{i}', name='sample', status=status,
                            severity=severity, is_deleted=deleted))
    db.flush()

    def read(status=None, severity=None, page=1):
        return list_alerts(db=db, page=page, page_size=1, keyword=None,
                           severity=severity, status=status, _=None).data

    first = read('firing,active')
    assert first.total == 2
    assert {first.items[0].status, read('firing,active', page=2).items[0].status} == {'firing', 'active'}
    assert read('firing,active', 'critical').total == 1
    assert read('resolved').total == 1
    assert read('unknown-source-state').total == 0
    assert read().total == 3
    db.add(MonitorAlert(fingerprint='sample-fatal',name='sample',status='firing',severity='fatal'))
    db.flush()
    assert read('firing,active','critical,fatal').total == 2
    assert read('firing,active','fatal').total == 1
