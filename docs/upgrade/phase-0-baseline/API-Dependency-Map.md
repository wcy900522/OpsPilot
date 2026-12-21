# 页面到数据的只读链路

前端路径相对于 `frontend/src`；后端 API、模型相对于 `backend/app`。此表是代码依赖，不是请求成功记录。

| 页面及组件 | API Client | 后端 API → 模型/事实 |
|---|---|---|
| Dashboard / 指标卡 | api/dashboard.js：operations-summary、signal-trends | api/dashboard.py → 告警、同步、发布等聚合；不能将合计当成云操作计数 |
| cloud-resource-center/Resources、cmdb/Assets | api/resources.js、api/cloudResourceCenter.js：/cloud-resource-center/resources | api/cloud_resource_center.py → models/cloud_resource.py；产品目录在 models/cloud_product_catalog.py |
| cmdb/SyncTasks / StatusTag | api/syncTasks.js：/sync-tasks | api/sync_tasks.py → services/sync_task_service.py → models/sync_task.py；仅有 account_id/page/page_size，无 status/time |
| applications/ApplicationList、Architecture | api/applications.js | api/applications.py → models/application_resource.py、application.py |
| finops/CostAnalysis、Billing | api/finops.js | api/finops.py → models/finops.py；明细多种金额，不能默认等于分析口径 |
| kubernetes/KubernetesResourceExplorer | api/kubernetes.js | api/kubernetes_center.py、k8s_management.py → 集群授权、对象读取；events/metrics/logs 分别授权和取数 |
| cicd/Pipelines、Releases | api/cicd.js | api/cicd_and_release.py → models/pipeline_build.py、release_process.py |
| monitoring/Alerts / StatusTag | api/monitoring.js：/monitoring/alerts | api/monitoring.py → models/monitoring.py；单值 status，和聚合的 firing+active 不等价 |
| log-center、automation/Executions | api/logCenter.js、api/automation.js | api/log_center.py、automation.py → models/log_center.py、automation.py |
| Login / el-form | stores/auth.js → api/auth.js | api/auth.py → models/user.py；不发送凭据，不调整 MFA |
