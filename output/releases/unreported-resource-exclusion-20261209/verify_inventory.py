import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import engine
from app.models.cloud_resource import CloudResource
from app.models.user import User
from app.services import account_service, cloud_product_catalog, dashboard_service
from app.services.cloud_resource_center_service import CloudResourceCenterService as Center
from app.services.resource_catalog_service import list_scan_catalog
from app.services.resource_visibility import resource_display_condition
from app.api.resources import resource_filters

out = Path('/work/my_cmdb/cloudcmdb/output/releases/unreported-resource-exclusion-20261209')
with engine.connect() as connection:
    connection.exec_driver_sql('SET TRANSACTION READ ONLY')
    connection.exec_driver_sql("SET LOCAL statement_timeout = '8s'")
    with Session(bind=connection) as db:
        active = CloudResource.inventory_state == 'active'
        before = db.scalar(select(func.count(CloudResource.id)).where(active))
        expected_ids = set(db.scalars(select(CloudResource.id).where(active, resource_display_condition())))
        hidden_ids = set(db.scalars(select(CloudResource.id).where(active, ~resource_display_condition())))
        assert len(expected_ids) + len(hidden_ids) == before
        actual = []
        page = 1
        while True:
            data = Center.list_resources(db, page=page, page_size=50)
            assert data.total == len(expected_ids)
            actual.extend(row.id for row in data.items)
            if len(actual) >= data.total: break
            page += 1
            assert page <= 100
        assert len(actual) == len(set(actual)) and set(actual) == expected_ids
        summary = Center.overview(db)
        assert summary['total_resources'] == len(expected_ids)
        assert Center.list_resources(db, page=1, page_size=20, status='Unreported').total == 0
        assert dashboard_service.get_summary(db).total_resources == len(expected_ids)
        assert sum(row.value for row in dashboard_service.get_type_stats(db)) == len(expected_ids)
        assert sum(row.value for row in dashboard_service.get_cloud_distribution(db)) == len(expected_ids)
        assert sum(account_service._resource_counts(db).values()) == len(expected_ids)
        admin = User(id=0, username='readonly-validation', password_hash='unused', role='admin', is_active=True)
        filters = resource_filters(db=db, user=admin).data
        assert 'Unreported' not in filters['statuses']
        catalog = list_scan_catalog(db, only_with_resources=True, page=1, page_size=200)
        assert all(row['inventory_count'] > 0 for row in catalog['items'])
        hidden_types = set(db.execute(select(CloudResource.account_id, func.upper(CloudResource.resource_type)).where(active, ~resource_display_condition())).all()) - set(db.execute(select(CloudResource.account_id, func.upper(CloudResource.resource_type)).where(active, resource_display_condition())).all())
        assert all((row['account_id'], row['resource_type'].upper()) not in hidden_types for row in catalog['items'])
        products = cloud_product_catalog.list_products(db, only_with_resources=True, page_size=200)
        assert all(row['resource_count'] > 0 for row in products['items'])
        topology = Center.topology(db)
        assert all(int(node['id'].split(':')[1]) not in hidden_ids for node in topology['nodes'] if node['type'] == 'resource')
        report = {
            'verified_at': datetime.now(timezone.utc).isoformat(), 'database_mode': 'read_only',
            'raw_active_inventory': before, 'hidden_unreported_or_empty': len(hidden_ids),
            'management_visible_inventory': len(expected_ids), 'operational_only': Center.overview(db, operational_only=True)['total_resources'],
            'nonzero_products': products['total'], 'nonzero_resource_types': catalog['total'],
            'pages_verified': page, 'list_overview_dashboard_account_totals_agree': True,
            'status_filter_removed': True, 'hidden_only_types_excluded': True, 'topology_excludes_hidden': True,
        }
        assert db.scalar(select(func.count(CloudResource.id)).where(active)) == before
out.joinpath('inventory-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(report, ensure_ascii=False))
