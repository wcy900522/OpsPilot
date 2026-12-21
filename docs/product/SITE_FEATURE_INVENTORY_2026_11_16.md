# ICH 全站功能清单（2026-11-16）

依据当前源码静态生成，反映管理员可见菜单上限，不等同于某个用户的实际授权菜单或独立业务能力数量。未执行业务写操作。

共 12 个主入口、116 个可见叶子菜单；162 个路由记录、146 个叶子路由、24 个重定向、29 个隐藏叶子路由。96 个视图文件中 84 个被当前路由引用。

## 运维驾驶舱（1）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 运维驾驶舱 | `/dashboard` | Dashboard.vue | dashboard:view |

## CMDB（3）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 资产中心 | `/cmdb/assets` | cmdb/Assets.vue | cloud_resource:view |
| 云账号管理 | `/cmdb/accounts` | cmdb/Accounts.vue | cloud_provider:manage |
| 同步日志 | `/cmdb/sync-tasks` | cmdb/SyncTasks.vue | cloud_resource:view |

## 云资源（22）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 云资源概览 | `/cloud-resource-center/overview` | cloud-resource-center/Overview.vue | cloud_resource:view |
| ECS / CVM | `/cloud-resource-center/ecs` | cloud-resource-center/Resources.vue | cloud_resource:view |
| RDS | `/cloud-resource-center/rds` | cloud-resource-center/Resources.vue | cloud_resource:view |
| Redis | `/cloud-resource-center/redis` | cloud-resource-center/Resources.vue | cloud_resource:view |
| OSS / COS | `/cloud-resource-center/oss` | cloud-resource-center/Resources.vue | cloud_resource:view |
| SLB / CLB | `/cloud-resource-center/lb` | cloud-resource-center/Resources.vue | cloud_resource:view |
| VPC | `/cloud-resource-center/vpc` | cloud-resource-center/Resources.vue | cloud_resource:view |
| EIP | `/cloud-resource-center/eip` | cloud-resource-center/Resources.vue | cloud_resource:view |
| DNS | `/cloud-resource-center/dns` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 注册域名 | `/cloud-resource-center/domains` | cloud-resource-center/Resources.vue | cloud_resource:view |
| K8s 集群资产 | `/cloud-resource-center/kubernetes` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 安全组 | `/cloud-resource-center/security-groups` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 云盘 | `/cloud-resource-center/disks` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 快照 | `/cloud-resource-center/snapshots` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 镜像 | `/cloud-resource-center/images` | cloud-resource-center/Resources.vue | cloud_resource:view |
| 标签管理 | `/cloud-resource-center/tags` | cloud-resource-center/Tags.vue | cloud_resource:tag |
| 操作记录 | `/cloud-resource-center/operations` | cloud-resource-center/Operations.vue | cloud_resource:view |
| 异步任务 | `/cloud-resource-center/tasks` | cloud-resource-center/Tasks.vue | cloud_task:manage |
| 云适配器 | `/cloud-resource-center/providers` | cloud-resource-center/Providers.vue | cloud_provider:manage |
| 资源关系拓扑 | `/cloud-resource-center/topology` | cloud-resource-center/Topology.vue | cloud_resource:view |
| 资源变更历史 | `/cloud-resource-center/history` | cloud-resource-center/History.vue | cloud_resource:view |
| 运营事件流 | `/cloud-resource-center/events` | cloud-resource-center/Events.vue | cloud_resource:view |

## 应用与业务（4）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 应用管理 | `/applications` | applications/ApplicationList.vue | 未标记；应核对后端权限 |
| 环境管理 | `/applications/environments` | applications/Environments.vue | 未标记；应核对后端权限 |
| 应用拓扑 | `/applications/topology` | applications/Topology.vue | 未标记；应核对后端权限 |
| 资源架构与归属 | `/applications/architecture` | applications/Architecture.vue | app:read |

## FinOps 云成本（7）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 成本总览 | `/finops/overview` | finops/Overview.vue | finops:overview |
| 费用分析 | `/finops/cost-analysis` | finops/CostAnalysis.vue | finops:cost_read |
| 业务系统成本 | `/finops/business-costs` | finops/BusinessCosts.vue | finops:cost_read |
| 账单与分摊 | `/finops/billing` | finops/Billing.vue | finops:cost_read |
| 资源效率 | `/finops/efficiency` | finops/Efficiency.vue | finops:recommendation_read |
| 优化执行 | `/finops/optimization` | finops/Optimization.vue | finops:recommendation_read |
| 预算与治理配置 | `/finops/governance` | finops/Governance.vue | finops:governance_manage |

## 交付中心（7）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| CI平台管理 | `/cicd/platforms` | cicd/Platforms.vue | 未标记；应核对后端权限 |
| 流水线管理 | `/cicd/pipelines` | cicd/Pipelines.vue | 未标记；应核对后端权限 |
| 发布管理 | `/cicd/releases` | cicd/Releases.vue | 未标记；应核对后端权限 |
| 审批管理 | `/cicd/approvals` | cicd/Approvals.vue | 未标记；应核对后端权限 |
| 发布历史 | `/cicd/history` | cicd/History.vue | 未标记；应核对后端权限 |
| 回滚管理 | `/cicd/rollback` | cicd/Rollback.vue | 未标记；应核对后端权限 |
| 发布统计 | `/cicd/statistics` | cicd/Statistics.vue | 未标记；应核对后端权限 |

## 容器平台（27）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| Kubernetes概览 | `/kubernetes/overview` | kubernetes/KubernetesOverview.vue | k8s:read |
| 集群管理 | `/kubernetes/clusters` | kubernetes/Clusters.vue | k8s:read |
| 节点管理 | `/kubernetes/nodes` | kubernetes/KubernetesResourceExplorer.vue | k8s:read |
| Namespace管理 | `/kubernetes/namespaces` | kubernetes/KubernetesResourceExplorer.vue | k8s:read |
| Pod | `/kubernetes/workloads/pods` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Deployment | `/kubernetes/workloads/deployments` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| StatefulSet | `/kubernetes/workloads/statefulsets` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| DaemonSet | `/kubernetes/workloads/daemonsets` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| ReplicaSet | `/kubernetes/workloads/replicasets` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Job | `/kubernetes/workloads/jobs` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| CronJob | `/kubernetes/workloads/cronjobs` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Service | `/kubernetes/network/services` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Endpoints | `/kubernetes/network/endpoints` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| EndpointSlice | `/kubernetes/network/endpointslices` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Ingress | `/kubernetes/network/ingresses` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| NetworkPolicy | `/kubernetes/network/networkpolicies` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| PV | `/kubernetes/storage/persistentvolumes` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| PVC | `/kubernetes/storage/persistentvolumeclaims` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| StorageClass | `/kubernetes/storage/storageclasses` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| ConfigMap | `/kubernetes/configuration/configmaps` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Secret | `/kubernetes/configuration/secrets` | kubernetes/KubernetesResourceExplorer.vue | k8s:read、k8s:read |
| Helm Releases | `/kubernetes/helm` | kubernetes/KubernetesHelm.vue | k8s:read |
| ArgoCD | `/kubernetes/argocd` | kubernetes/KubernetesArgoCD.vue | k8s:read |
| Events | `/kubernetes/events` | kubernetes/KubernetesResourceExplorer.vue | k8s:read |
| 资源发现与同步 | `/kubernetes/discovery` | kubernetes/KubernetesDiscovery.vue | k8s:read |
| 访问授权 | `/kubernetes/access-grants` | kubernetes/KubernetesAccessGrants.vue | k8s:scope_manage |
| 终端审计 | `/kubernetes/exec-audit` | kubernetes/KubernetesExecAudit.vue | k8s:exec_audit |

## 监控与告警（14）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 监控总览 | `/monitoring/overview` | monitoring/Overview.vue | monitor:view |
| 主机监控 | `/monitoring/hosts` | monitoring/Objects.vue | monitor:view |
| Kubernetes监控 | `/monitoring/kubernetes` | monitoring/Objects.vue | monitor:view |
| 应用监控 | `/monitoring/applications` | monitoring/Objects.vue | monitor:view |
| 数据库监控 | `/monitoring/databases` | monitoring/Targets.vue | monitor:view |
| 中间件监控 | `/monitoring/middleware` | monitoring/Targets.vue | monitor:view |
| 自定义监控 | `/monitoring/custom` | monitoring/Targets.vue | monitor:view |
| 域名 SSL 证书 | `/monitoring/certificates` | monitoring/Certificates.vue | monitor:view |
| Dashboard | `/monitoring/dashboards` | monitoring/Dashboards.vue | dashboard:view |
| 告警中心 | `/monitoring/alerts` | monitoring/Alerts.vue | alert:view |
| 告警规则 | `/monitoring/alert-rules` | monitoring/AlertRules.vue | alert:view |
| 通知渠道 | `/monitoring/notifications` | monitoring/Notifications.vue | notification:manage |
| SLA统计 | `/monitoring/sla` | monitoring/Sla.vue | sla:view |
| 监控设置 | `/monitoring/settings` | monitoring/Settings.vue | monitor:edit |

## 日志分析（10）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 日志概览 | `/log-center/overview` | log-center/Overview.vue | log:view |
| 日志检索 | `/log-center/search` | log-center/Search.vue | log:view |
| Linux日志 | `/log-center/linux` | log-center/Sources.vue | log:view |
| Windows日志 | `/log-center/windows` | log-center/Sources.vue | log:view |
| Kubernetes日志 | `/log-center/kubernetes` | log-center/Sources.vue | log:view |
| 应用日志 | `/log-center/applications` | log-center/Sources.vue | log:view |
| 审计日志 | `/log-center/audit` | log-center/Audit.vue | log:view |
| 日志分析 | `/log-center/analysis` | log-center/Analysis.vue | log:view |
| 日志归档 | `/log-center/archives` | log-center/Archives.vue | log_archive:manage |
| 日志配置 | `/log-center/settings` | log-center/Settings.vue | log_provider:manage |

## 自动化（7）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 自动化概览 | `/automation/overview` | automation/Overview.vue | automation:view |
| 脚本库 | `/automation/scripts` | automation/Scripts.vue | automation_script:view |
| 作业模板 | `/automation/jobs` | automation/Jobs.vue | automation_job:view |
| 场景模板 | `/automation/templates` | automation/Templates.vue | automation_template:view |
| 调度计划 | `/automation/schedules` | automation/Schedules.vue | automation_schedule:view |
| 执行中心 | `/automation/executions` | automation/Executions.vue | automation_execution:view |
| 执行审批 | `/automation/approvals` | automation/Approvals.vue | automation_approval:manage |

## 主机运维（9）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 服务器资源 | `/operations/resources` | operations/ServerResources.vue | 未标记；应核对后端权限 |
| 服务器管理 | `/operations/management` | operations/ServerManagement.vue | 未标记；应核对后端权限 |
| 文件管理 | `/operations/files` | operations/FileManager.vue | 未标记；应核对后端权限 |
| 命令审计 | `/operations/command-audit` | operations/CommandAudit.vue | 未标记；应核对后端权限 |
| 登录审计 | `/operations/login-audit` | operations/LoginAudit.vue | 未标记；应核对后端权限 |
| 会话管理 | `/operations/sessions` | operations/SessionManagement.vue | 未标记；应核对后端权限 |
| 会话回放 | `/operations/replay` | operations/SessionReplay.vue | 未标记；应核对后端权限 |
| 权限授权 | `/operations/permissions` | operations/PermissionGrant.vue | 未标记；应核对后端权限 |
| 运维统计 | `/operations/statistics` | operations/Statistics.vue | 未标记；应核对后端权限 |

## 平台管理（5）

| 功能入口 | 路径 | 实现页面 | 路由权限标记 |
|---|---|---|---|
| 用户管理 | `/system/users` | system/Users.vue | user:read |
| 角色管理 | `/system/roles` | system/Roles.vue | role:read |
| 权限管理 | `/system/permissions` | system/Permissions.vue | role:read |
| 数据字典 | `/system/dictionaries` | system/Dictionaries.vue | dict:read |
| 操作日志 | `/system/audit-logs` | system/AuditLogs.vue | audit:read |

## 隐藏叶子路由

隐藏可能用于兼容、详情或从业务页进入，不能据此认定功能应删除。

| 名称 | 路径 | 类型 |
|---|---|---|
| ChangePassword | `/change-password` | 实际页面 |
| Login | `/login` | 实际页面 |
| 资源列表 | `/cmdb/resources` | 实际页面 |
| 全部云资源 | `/cloud-resource-center/resources` | 实际页面 |
| 云监控 | `/cloud-resource-center/monitoring` | 重定向 |
| 批量操作 | `/cloud-resource-center/batch` | 重定向 |
| 资源生命周期 | `/cloud-resource-center/lifecycle` | 重定向 |
| 成本分析 | `/cloud-resource-center/costs` | 重定向 |
|  | `/kubernetes/workloads` | 重定向 |
|  | `/kubernetes/services` | 重定向 |
|  | `/kubernetes/ingress` | 重定向 |
|  | `/kubernetes/workloads-legacy` | 重定向 |
| 全文搜索 | `/log-center/fulltext` | 重定向 |
| AutomationPlaybooks | `/automation/playbooks` | 重定向 |
| AutomationShell | `/automation/shell` | 重定向 |
| AutomationPython | `/automation/python` | 重定向 |
| AutomationPowerShell | `/automation/powershell` | 重定向 |
| AutomationRepository | `/automation/repository` | 重定向 |
| AutomationBatch | `/automation/batch` | 重定向 |
| AutomationInspection | `/automation/inspection` | 重定向 |
| AutomationHealing | `/automation/healing` | 重定向 |
| AutomationDeploy | `/automation/deploy` | 重定向 |
| AutomationHistory | `/automation/history` | 重定向 |
| AutomationLogs | `/automation/logs` | 重定向 |
| AutomationStatistics | `/automation/statistics` | 重定向 |
| SSH终端 | `/operations/ssh-terminal` | 实际页面 |
| Windows命令审计 | `/operations/windows-commands` | 实际页面 |
| Windows服务管理 | `/operations/windows-services` | 实际页面 |
| Windows文件审计 | `/operations/windows-files` | 实际页面 |

## 未被当前路由或源码 Vue 导入引用的视图候选

仅标记为清理候选；删除前仍须检查构建规则、测试、外部入口及历史兼容需求。

- `frontend/src/views/Accounts.vue`（源码引用：0）
- `frontend/src/views/Resources.vue`（源码引用：0）
- `frontend/src/views/SyncTasks.vue`（源码引用：0）
- `frontend/src/views/cloud-resource-center/Costs.vue`（源码引用：0）
- `frontend/src/views/kubernetes/ArgoCD.vue`（源码引用：0）
- `frontend/src/views/kubernetes/Helm.vue`（源码引用：0）
- `frontend/src/views/kubernetes/Ingress.vue`（源码引用：0）
- `frontend/src/views/kubernetes/Namespaces.vue`（源码引用：0）
- `frontend/src/views/kubernetes/Services.vue`（源码引用：0）
- `frontend/src/views/kubernetes/Workloads.vue`（源码引用：0）
- `frontend/src/views/operations/SessionPlayback.vue`（源码引用：0）
- `frontend/src/views/operations/WindowsManagement.vue`（源码引用：0）

## 后端接口声明分布

统计范围为 `backend/app/api/router.py` 注册模块中的 HTTP/WS 装饰器声明，不包含 `main.py` 的健康接口及单独 WebSocket 路由；不等同于线上 OpenAPI 总数。该范围共 477 项声明，未发现完全相同的 method + path 重复。

| API 模块 | 声明数 |
|---|---|
| accounts.py | 6 |
| applications.py | 36 |
| audit.py | 14 |
| auth.py | 5 |
| automation.py | 20 |
| cicd_and_release.py | 31 |
| cloud_resource_center.py | 22 |
| dashboard.py | 15 |
| file_manager.py | 9 |
| finops.py | 55 |
| k8s_management.py | 42 |
| kubernetes_center.py | 56 |
| log_center.py | 17 |
| monitoring.py | 45 |
| operations.py | 12 |
| permissions.py | 5 |
| rbac.py | 11 |
| resources.py | 5 |
| server_management.py | 14 |
| session_recording_api.py | 6 |
| sessions_replay.py | 3 |
| ssl_certificates.py | 6 |
| statistics.py | 6 |
| sync_tasks.py | 1 |
| system.py | 5 |
| terminal.py | 8 |
| users.py | 10 |
| windows_management.py | 12 |

路由中同名、同路径叶子项的静态检查均未发现重复；这里的功能冗余主要指语义、入口和操作流程重叠。
