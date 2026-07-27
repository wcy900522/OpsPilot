# OpsPilot V3.0 信息架构重构与后续开发总结报告

> 完成日期：2026-07-22（Asia/Shanghai）  
> 部署形态：本地 Nginx + 本地 Vue 静态产物 + 本地 FastAPI；PostgreSQL 使用 Docker  
> 报告范围：运维驾驶舱、云资源、FinOps、菜单路由、Kubernetes 舰队、自动化调度与真实环境验收

## 1. 最终结论

本次批准的四项信息架构需求已经完成开发和真实环境回归：资源总览与云资源中心已经形成不同职责，费用展示统一收口到 FinOps，菜单和重复路由完成整理，Kubernetes 总览升级为多集群实时舰队与 2.5D 资源空间。

后续开发又关闭了审计中发现的一个明确假入口：`/automation/schedules` 不再复用场景模板页，现已具备独立页面、真实 CRUD、Cron/时区校验、到期执行、立即执行、RBAC 和执行审计链路。

最终验证结果为：后端 `205 passed`，前端生产构建通过，真实浏览器 `11 passed`。本轮不存在测试失败或仅靠 Toast 模拟成功的新增功能。

## 2. 已交付功能

### 2.1 运维驾驶舱

- 首页由“多云资源总览”调整为“运维驾驶舱”。
- 只展示活动告警、失败同步、失败云操作、自动化失败、发布失败、Kubernetes 接入状态、服务健康和运营事件流。
- 移除资源类型、云厂商、地域、资源明细和所有费用金额。
- 新增专用聚合接口：
  - `GET /api/dashboard/operations-summary`
  - `GET /api/dashboard/activity-feed`
  - `GET /api/dashboard/service-health`
- 严重告警同时过滤活动状态与 `critical/fatal`，不再把已恢复告警计入严重待办。

### 2.2 云资源与 CMDB 职责拆分

- 云资源概览只负责云产品结构、状态、地域、标签、首次发现、失联和任务治理。
- `/api/cloud-resource-center/overview` 不再返回 `monthly_cost`。
- 新增 `/cloud-resource-center/resources` 统一下钻页面，支持厂商、类型、地域、状态和库存状态筛选。
- 图表不再跳转到同构的 CMDB 资产页面。
- 新增 `CloudResource.first_seen_at`，区分 OpsPilot 首次发现与云厂商资源创建时间。
- Alembic 与 PostgreSQL 当前版本均为 `0044_cloud_resource_first_seen`。

### 2.3 FinOps 费用统一

- 新增统一页面 `/finops/cost-analysis`。
- 支持日、月、年费用切换以及每个云的所选日、本月、本年费用矩阵。
- 支持 CNY、USD 和标准金额、应付、实付、原价四种口径。
- 展示趋势、云厂商构成、产品 Top 20、缺失日期、缺失金额口径和口径回退。
- 日账单不可用时明确显示不可用，不使用月费用平均值伪造每日费用。
- 非管理员按账号权限过滤 Provider 结果。
- Dashboard 和云资源旧费用 API 保留兼容响应，并返回 `Deprecation` 与 successor `Link`。

### 2.4 菜单与路由

- 一级菜单统一为运维驾驶舱、CMDB、云资源、应用与业务、FinOps 云成本、交付中心、容器平台、监控与告警、日志分析、自动化、主机运维和平台管理。
- 云资源通过虚拟菜单分组区分计算、数据服务、网络与安全、存储、容器资产、资源治理、任务与变更和云适配配置。
- 云成本、云监控、云批量操作、生命周期、日志全文检索以及自动化脚本/模板/执行/统计均收敛到 canonical route。
- 旧路由采用隐藏重定向，避免破坏收藏、通知链接和历史入口。

### 2.5 Kubernetes 舰队和视觉

- 新增 `GET /api/kubernetes/overview` 多集群实时接口。
- 最多 4 个集群并发探测，单集群失败不会阻断舰队页面。
- 实时汇总 Node、Namespace、Pod、Deployment、StatefulSet、DaemonSet、Service、Ingress 和 PVC。
- 按 Kubernetes Access Grant 过滤集群和 Namespace；Namespace 级用户不会获得集群级资源数量。
- 新总览包含集群切换、资源域列表、实时清单和 CSS 2.5D 资源空间。
- 2.5D 只表达聚合规模，页面明确说明不虚构 Node–Pod 绑定。
- 视觉改造延续现有 Vue3、Element Plus 和深色设计变量，并提供 Reduced Motion 降级。

### 2.6 自动化调度计划

- 数据源：现有 `automation_schedule` 数据表。
- API：列表、创建、更新、删除、立即执行。
- 校验：APScheduler `CronTrigger` 五段式 Cron + IANA 时区。
- 运行：后台每 30 秒扫描到期计划，使用数据库 `next_run_at` 判断是否到期。
- 去重：派发前先推进下一执行时间并提交，避免同一计划被连续重复领取。
- 审计：自动触发使用 `trigger_type=schedule`，立即执行使用 `schedule_manual`。
- 权限：`automation_schedule:view/edit/delete` 与 `automation_execution:execute`。
- 页面：独立 `Schedules.vue`，包含分页、搜索、启停、Cron 预设、错误态、空态和权限感知操作。

## 3. 真实调用链

```text
Browser
  -> local Nginx :80
    -> Vue static dist
    -> /api/* -> FastAPI :8000
      -> Router permission dependency
        -> Service
          -> PostgreSQL container
          -> Kubernetes API Server / Prometheus / Provider API
```

关键链路：

```text
Dashboard -> dashboard aggregate APIs -> monitoring/sync/change/automation/release facts
Cloud overview -> CloudResource fact table -> canonical resource drill-down
FinOps page -> cost analytics APIs -> CloudCostLineItem + CloudBillSnapshot
K8s fleet -> Kubernetes overview API -> permission scope -> live Kubernetes API
Schedule scanner -> AutomationSchedule -> AutomationJob -> AutomationService.execute
                 -> AutomationExecution + AutomationLog + command audit
```

## 4. 运行环境问题与处理

首次浏览器回归发现 Nginx 已加载最新前端，但 8000 端口仍运行旧 FastAPI 进程，导致新 Dashboard、FinOps 和 Kubernetes 舰队 API 不存在。该问题不是前端数据降级，而是运行态版本不一致。

处理过程：

1. 保留 Nginx 和 Docker PostgreSQL。
2. 平滑停止旧 Uvicorn。
3. 使用项目 `.venv` 启动当前源码的 FastAPI。
4. 确认数据库初始化、默认权限补齐和 APScheduler 启动成功。
5. 重新执行信息架构与 Kubernetes 浏览器套件，全部通过。

当前监听关系：Nginx `:80`、FastAPI `127.0.0.1:8000`、PostgreSQL `127.0.0.1:5432`、ArgoCD 本地隧道 `127.0.0.1:18080`。

## 5. 验证结果

| 验证项 | 结果 |
|---|---|
| 后端全量 pytest | `205 passed in 143.48s` |
| 自动化调度专项测试 | `4 passed`，已包含在 205 项全量中 |
| 前端生产构建 | 通过，2483 modules transformed |
| Playwright 真实浏览器 | `11 passed (2.3m)` |
| Dashboard 职责边界 | 通过；未调用旧费用/资产分布 API |
| 云资源无费用字段 | 通过；响应无 `monthly_cost/cost` |
| 旧成本路由迁移 | 通过；跳转 `/finops/cost-analysis` |
| FinOps 日/月/年 | 通过；切换触发 canonical analytics API |
| Kubernetes 舰队与下钻 | 通过；保留 `cluster_id` |
| Pod Watch / Node Metrics | 通过；经 Nginx 读取真实数据 |
| Kubernetes CSV 队列 | 通过；真实后台任务、下载、取消与重试 |
| ArgoCD / Discovery 状态 | 通过；真实配置或明确空态 |
| 自动化调度页面 | 通过；调用真实 schedule registry API |
| `git diff --check` | 通过 |

Chromium 缓存保留在原位置，没有清理或重新下载。

## 6. 安全与真实性

- 新 Dashboard API 使用 `dashboard:view`。
- FinOps 结果按账号与应用权限范围过滤。
- Kubernetes 舰队按集群和 Namespace 授权裁剪，避免资源数量侧信道。
- 自动化调度新增独立查看、编辑、删除权限；页面和 API 双重控制。
- Secret、Token、云 AK/SK、管理员密码均未写入报告或测试源码。
- 调度立即执行和自动触发都进入真实执行审计，不返回伪成功。
- 服务未配置、不可用、无数据、无权限和 0 数据保持不同语义。

## 7. 未纳入本轮完成声明的事项

以下属于下一阶段架构演进，不影响本轮需求验收：

1. Dashboard K8s/CI 状态仍主要基于保存状态，后续应消费短 TTL 主动健康快照。
2. FinOps `billing_date` 字符串和 Float 金额仍需演进为日期与 Decimal，并做账单迁移对账。
3. 云资源漂移结果尚未形成可靠的“最新事实”持久化模型。
4. `application_resources` 与 `application_resource_bindings` 仍需确定唯一归属模型。
5. Kubernetes Ready Node、Pod Phase、Requests、Pending PVC、无后端 Service 等深层态势尚未全部进入舰队总览。
6. Loki、Alertmanager 和 Kubernetes API Server 正式证书由用户补齐测试环境后继续验收。

## 8. 下一阶段建议

1. 优先完成财务日期/Decimal 模型和真实账单对账，提升 FinOps 财务可信度。
2. 建立带短 TTL、超时和观测时间的领域健康快照，供 Dashboard 消费。
3. 统一应用资源归属模型，再推进业务成本、监控和发布关系闭环。
4. 在证书、Loki、Alertmanager 环境补齐后执行可观测性生产验收。
5. 再扩展 Kubernetes 深层风险指标，所有指标继续坚持真实来源和权限范围。

## 9. 交付文档

- `INFORMATION_ARCHITECTURE_COST_AND_K8S_VISUAL_AUDIT_20260722.md`
- `METRIC_DEFINITION_AND_ROUTE_MIGRATION_MATRIX_20260722.md`
- `INFORMATION_ARCHITECTURE_REFACTOR_IMPLEMENTATION_STATUS_20260722.md`
- `INFORMATION_ARCHITECTURE_REFACTOR_COMPLETION_REPORT_20260722.md`

## 10. 2026-07-23 后续优先项完成

本报告第 7 节列出的前四项后续架构演进已经完成：财务 DATE/Decimal、Dashboard 主动 TTL 健康快照、云资源漂移最新事实、应用资源归属 canonical 统一。数据库已演进到 `0049_app_resource_unify`，后端全量 `209 passed`，最终 Playwright `14 passed`。登录超时后无法自动退出的问题也已统一修复并完成 401 浏览器回归。

完整实现、迁移对账、备份和当前外部运行风险见 `ARCHITECTURE_HARDENING_COMPLETION_REPORT_20260723.md`。Loki、Alertmanager、Kubernetes API Server 正式证书生产验收继续保持暂停。
