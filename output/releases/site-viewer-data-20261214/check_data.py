import inspect
import json
import sys
from sqlalchemy import select, text
from sqlalchemy.orm import load_only
from app.api import accounts, applications, cicd_and_release, k8s_management, kubernetes_center, sync_tasks, cloud_resource_center, cloud_product_catalog, dashboard
from app.database.session import SessionLocal
from app.models.user import User
from app.services import dashboard_service
from app.services.finops_service import FinOpsService
from app.services.rbac_service import RBACService
from app.core.site_viewer import SITE_VIEWER, SITE_VIEWER_CODES


def invoke(endpoint, **params):
    query = {key: param.default.default for key, param in inspect.signature(endpoint).parameters.items()
             if hasattr(param.default, 'default')}
    return endpoint(**query, **params)


with SessionLocal() as database:
    database.execute(text('SET TRANSACTION READ ONLY'))
    database.execute(text("SET LOCAL statement_timeout = '10s'"))
    assert database.scalar(text('SHOW transaction_read_only')) == 'on'
    viewer = database.scalar(select(User).where(User.username == SITE_VIEWER).options(
        load_only(User.id, User.role, User.is_active, User.must_change_password, raiseload=True)))
    assert viewer.role == SITE_VIEWER and viewer.is_active and not viewer.must_change_password
    codes = RBACService.get_user_permission_codes(database, viewer)
    assert set(codes) == SITE_VIEWER_CODES
    guards = 0
    for module in (accounts, sync_tasks, cloud_product_catalog, dashboard, cloud_resource_center):
        for route in module.router.routes:
            for dependency in route.dependant.dependencies:
                guard = dependency.call
                if getattr(guard, 'rbac', {}).get('allow_site_viewer'):
                    assert route.methods == {'GET'} and guard(user=viewer, db=database) is viewer
                    guards += 1
    assert guards == 7
    summaries = accounts.list_accounts(database, viewer).data
    assert all(not (row.access_key_masked or row.remark or row.provider_config) for row in summaries)
    if '--browser' in sys.argv:
        print(json.dumps(dict(user=dict(role=viewer.role, permissions=codes), accounts=[row.model_dump(mode='json') for row in summaries])))
    else:
        resources = RBACService.accessible_resource_ids(database, viewer, 'view')
        assert resources is None
        summary = dashboard_service.get_summary(database, resource_ids=resources)
        sync = invoke(sync_tasks.list_sync_tasks, db=database, user=viewer).data
        assert all(row.error_message is None for row in sync.items)
        apps = invoke(applications.list_applications, db=database, current_user=viewer).data
        pipelines = invoke(cicd_and_release.list_pipelines, db=database, current_user=viewer).data
        clusters = invoke(k8s_management.list_clusters, db=database, current_user=viewer)['data']
        targets = kubernetes_center._fleet_overview_targets(database, viewer)
        assert len(targets) == clusters['total'] and all(scope['inventory_only'] for cluster, scope in targets)
        metrics = dict(permissions=len(codes), guards=guards, accounts=len(summaries), resources=summary.total_resources,
                       sync=sync.total, applications=apps.total, pipelines=pipelines.total, clusters=clusters['total'])
        print(json.dumps(metrics))
        assert all(metrics.values())
        inventory = invoke(cloud_resource_center.list_resources, db=database, user=viewer).data
        products = invoke(cloud_product_catalog.list_products, db=database, user=viewer).data
        system_ids, application_ids = FinOpsService.data_scope(database, user_id=viewer.id, role=viewer.role)
        systems = FinOpsService.list_business_systems(database, system_ids=system_ids)
        costs = FinOpsService.list_cost_line_items(database, system_ids=system_ids, limit=1)
        assert inventory.items and products['items']
        print(json.dumps(dict(inventory=inventory.total, products=products['total'], systems=len(systems),
                              cycle=costs['billing_cycle'], cost_lines=costs['total'])))
    database.rollback()
