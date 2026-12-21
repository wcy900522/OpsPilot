from pathlib import Path
from datetime import datetime,timedelta,timezone
import json,sys
from sqlalchemy import text,select,func,case,or_
from app.database.session import SessionLocal
from app.models.automation import AutomationExecution
from app.models.cloud_resource_center import CloudResourceTask
from app.models.release_process import ReleaseProcess
from app.models.sync_task import SyncTask
from app.services.dashboard_activity_service import get_task_activity
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 result={'activity':get_task_activity(db),'sources':[]}
 for model,end,start in [(CloudResourceTask,CloudResourceTask.ended_at,CloudResourceTask.created_at),(AutomationExecution,AutomationExecution.ended_at,AutomationExecution.created_at),(ReleaseProcess,ReleaseProcess.completed_at,ReleaseProcess.created_at),(SyncTask,SyncTask.end_time,SyncTask.start_time)]:
  rows=db.execute(select(model.status,func.count(),func.sum(case((end.is_(None),1),else_=0))).where(or_(start>=datetime.now(timezone.utc)-timedelta(days=2),end>=datetime.now(timezone.utc)-timedelta(days=2))).group_by(model.status)).all()
  result['sources'].append({'table':model.__tablename__,'statuses':[{'status':s,'count':n,'missing_end':m} for s,n,m in rows]})
 db.rollback()
Path('../output/diagnostics/task-outcomes-20261109/' + (sys.argv[1] if len(sys.argv)>1 else 'baseline.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n')
print(json.dumps({'activity':{k:v for k,v in result['activity'].items() if k!='series'},'sources':result['sources']},ensure_ascii=False,default=str))
