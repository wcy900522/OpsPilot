"""Aggregate production adoption facts only; read-only and no content/credentials."""
from datetime import datetime, timezone
import json
from sqlalchemy import inspect, text
from app.database.session import SessionLocal

names = (
    'cloud_accounts','cloud_resources','applications','environments','business_systems',
    'ci_platforms','pipelines','release_processes','k8s_clusters','monitor_datasource',
    'monitor_dashboard','monitor_alert_rule','monitor_notification','monitor_sla',
    'ssl_certificates','log_provider','log_source','log_archive','log_saved_query',
    'automation_script','automation_job','automation_template','automation_schedule','automation_execution',
    'ops_host_credentials','ops_sessions','finops_tasks','finops_budgets',
    'cloud_cost_line_items','finops_recommendations','application_resource_bindings',
)
report = {'observed_at': datetime.now(timezone.utc).isoformat(), 'counts': {},
          'scope': 'Total stored rows, including historical or soft-deleted records; not user usage analytics'}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    db.execute(text("SET LOCAL statement_timeout='5s'"))
    tables = set(inspect(db.connection()).get_table_names())
    for name in names:
        report['counts'][name] = db.scalar(text(f'SELECT count(*) FROM "{name}"')) if name in tables else None
    db.rollback()
print(json.dumps(report,ensure_ascii=False,indent=2))
