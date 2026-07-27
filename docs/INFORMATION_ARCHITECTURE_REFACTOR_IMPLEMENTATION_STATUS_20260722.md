# OpsPilot V3.0 信息架构与视觉重构实施状态

> 日期：2026-07-22（Asia/Shanghai）  
> 范围：运维驾驶舱、云资源、FinOps、菜单与路由、Kubernetes 舰队总览  
> 部署边界：前后端为本地进程并经本地 Nginx 提供服务；PostgreSQL 运行于 Docker

## 1. 结论

本轮需求已完成代码实施：资源总览已改为跨域运维驾驶舱，云资源页面只承担资源经营与治理，费用统一进入 FinOps 分析入口，重复菜单和路由已收敛，Kubernetes 总览已升级为多集群实时舰队和 2.5D 资源空间。

“已完成”仅指本轮批准的信息架构与页面改造范围，不代表整个 OpsPilot 或全部 Kubernetes 深层指标已经达到最终形态。财务数据类型演进、驾驶舱主动探测、漂移事实持久化和浏览器 E2E 属于明确保留的后续项。

## 2. 页面职责落地

| 页面 | 当前唯一职责 | 已移除的重复内容 | 数据入口 |
|---|---|---|---|
| `/dashboard` | 跨域异常、失败任务、服务健康、运营事件与处置入口 | 云厂商/资源类型/地域分布、资源明细、费用金额 | `/api/dashboard/operations-summary`、`activity-feed`、`service-health` |
| `/cloud-resource-center/overview` | 云产品结构、状态、地域、标签、首次发现、失联与任务治理 | 所有费用卡片和费用响应字段 | `/api/cloud-resource-center/overview` |
| `/cloud-resource-center/resources` | 云资源图表的统一明细下钻 | 跳转到同构 CMDB 资产列表 | `/api/cloud-resource-center/resources` |
| `/finops/cost-analysis` | 日/月/年费用、各云矩阵、趋势、产品结构和数据完整度 | 分散在 Dashboard 与云资源中的费用展示 | `/api/finops/cost-analytics/summary`、`providers` |
| `/kubernetes/overview` | 权限范围内多集群实时态势、集群切换和资源域下钻 | 单纯数字卡片总览 | `/api/kubernetes/overview` |

## 3. 后端实施证据

### 3.1 运维驾驶舱

- `backend/app/api/dashboard.py` 新增三个受 `dashboard:view` 控制的聚合接口。
- `backend/app/services/dashboard_service.py` 汇总活动严重告警、24 小时同步/操作/自动化/发布失败、Kubernetes 保存状态和平台服务四态。
- 严重活动告警同时过滤 `status in (firing, active)` 与 `severity in (critical, fatal)`。
- 事件流保留 `source_type`、`source_id`、发生时间和来源路由。

### 3.2 云资源

- `backend/app/services/cloud_resource_center_service.py` 的概览响应不再计算或返回费用。
- `CloudResource.first_seen_at` 独立表示 OpsPilot 首次发现时间，不覆盖云厂商 `created_time`。
- Alembic `0044_cloud_resource_first_seen` 已实际应用到 PostgreSQL；迁移前备份位于 `backups/pre_info_architecture_20260722.dump`。
- 统一资源接口支持 `cloud_type`、`resource_type`、`region`、`status` 和 `inventory_state` 筛选。

### 3.3 FinOps

- `GET /api/finops/cost-analytics/summary` 提供日/月/年趋势、期间金额、厂商构成、产品 Top 20 和数据完整度。
- `GET /api/finops/cost-analytics/providers` 提供每个云的所选日、本月和本年费用矩阵。
- 支持 CNY/USD 与标准金额、应付、实付、原价口径。
- 缺少真实日账单时返回不可用，不用月均值伪造日费用。
- 非管理员结果按账号权限过滤，不暴露无权账号对应的 Provider 信息。
- Dashboard 和云资源旧费用 API 仅兼容保留，并返回弃用响应头与 successor 链接。

### 3.4 Kubernetes 舰队

- `GET /api/kubernetes/overview` 以 `cluster_id` 和当前用户 Access Grant 为边界。
- 每批最多 4 个集群并发实时查询；一个集群失败不会使整页失败。
- 实时聚合 Node、Namespace、Pod、Deployment、StatefulSet、DaemonSet、Service、Ingress、PVC。
- Namespace 级授权用户不获得集群级资源数量，避免越权侧信道。
- 前端 2.5D 只表达聚合资源规模，并明确声明不虚构 Node–Pod 绑定关系。

## 4. 导航与路由实施

- 一级菜单已统一为：运维驾驶舱、CMDB、云资源、应用与业务、FinOps 云成本、交付中心、容器平台、监控与告警、日志分析、自动化、主机运维、平台管理。
- 云资源菜单通过 `meta.menuGroup` 分为计算、数据服务、网络与安全、存储、容器资产、资源治理、任务与变更、云适配配置。
- 费用 canonical route 为 `/finops/cost-analysis`；`/cloud-resource-center/costs` 仅作隐藏兼容跳转。
- 云监控、云批量操作、生命周期、日志全文检索及自动化脚本/模板/执行/统计重复入口已收敛到唯一 canonical route。

完整迁移关系见 `METRIC_DEFINITION_AND_ROUTE_MIGRATION_MATRIX_20260722.md`。

## 5. 验证记录

| 验证项 | 结果 | 证据/说明 |
|---|---|---|
| 后端全量测试 | 通过 | `205 passed in 143.48s` |
| 前端生产构建 | 通过 | Vite 构建完成；仅依赖包 `#__PURE__` 注释警告 |
| Alembic heads | 通过 | `0044_cloud_resource_first_seen` |
| PostgreSQL 当前版本 | 通过 | `0044_cloud_resource_first_seen (head)` |
| 迁移前数据库备份 | 完成 | `backups/pre_info_architecture_20260722.dump` |
| 浏览器 E2E | 通过 | 本地 Nginx + FastAPI + Docker PostgreSQL；`11 passed (2.3m)` |

## 6. 明确保留项

| 优先级 | 保留项 | 当前风险 | 后续验收条件 |
|---|---|---|---|
| P1 | Dashboard 主动健康探测 | K8s/CI 摘要目前反映保存状态，可能晚于实时状态 | 消费带超时/缓存的领域健康快照并显示 `observed_at` |
| P1 | 财务字段模型演进 | `billing_date` 字符串、金额 Float 不满足严格财务精度 | 日期类型、Decimal、迁移对账和财务样本验收 |
| P1 | 漂移最新事实持久化 | 云资源漂移无法作为稳定的最新聚合事实 | 建立最近对账结果、索引、观测时间与下钻一致性测试 |
| P1 | 应用资源归属模型统一 | `application_resources` 与 `application_resource_bindings` 并存 | 明确 canonical 表、迁移历史关系并完成数量/费用对账 |
| P2 | Kubernetes 深层态势 | 舰队已给出规模，但 Ready、Phase、Requests、无 Endpoint 服务未进入总览 | 逐项定义指标窗口、来源和权限后接入，不用推测值 |

Loki、Alertmanager 与 Kubernetes API Server 正式证书不在本轮阻塞范围；用户已明确将在测试环境补齐后继续验证。Chromium 缓存未清理。

## 7. 下一次继续开发的起点

1. 使用真实账单样本完成日/月/年及各云合计对账，确认时区、币种与金额口径。
2. 将驾驶舱 Kubernetes 状态改为消费短 TTL 的舰队健康快照，避免每次首页请求直接探测 API Server。
3. 完成财务日期/Decimal 模型、漂移最新事实和应用资源归属模型的专项演进。
4. 在 Loki、Alertmanager 和正式证书补齐后，继续完成可观测性与证书校验验收。

## 8. 后续追加完成：自动化调度计划

- `/automation/schedules` 已从复用 `Templates.vue` 改为独立 `Schedules.vue`，不再存在菜单名称与页面职责不一致。
- 后端新增调度计划列表、创建、更新、删除和立即执行 API。
- 服务端使用 APScheduler `CronTrigger` 校验五段式 Cron 与 IANA 时区，保存真实 `next_run_at`。
- 后台每 30 秒扫描到期计划，先推进下一执行时间再派发作业，降低重复触发风险。
- 自动触发写入 `AutomationExecution.trigger_type=schedule`，手动立即执行写入 `schedule_manual`。
- 新增 `automation_schedule:view/edit/delete` 权限；前端与后端同时控制操作能力。
- 调度服务单元测试 4 项通过，真实页面已纳入 11 项 Playwright 全量回归。

## 9. 2026-07-23 架构加固更新

此前第 6 节列出的四项 P1 已完成：

| 原保留项 | 当前状态 | 证据 |
|---|---|---|
| Dashboard 主动健康探测 | 已完成 | `platform_health_snapshots` + 60 秒探测 + 150 秒 TTL；K8s/Prometheus 实测 200 |
| 财务字段模型演进 | 已完成 | `0045`、`0046`；DATE + NUMERIC；账单迁移无金额损失 |
| 漂移最新事实持久化 | 已完成 | `0048`；最新事实 + 追加观测；概览和下钻同源 |
| 应用资源归属模型统一 | 已完成 | `0049`；云资源 canonical + K8s runtime canonical；实库 60 条对账通过 |

PostgreSQL 当前为 `0049_app_resource_unify (head)`；最终 Playwright 为 `13 passed`。完整证据见 `ARCHITECTURE_HARDENING_COMPLETION_REPORT_20260723.md`。

仍暂停：Loki、Alertmanager、Kubernetes API Server 正式证书生产验收。当前外部状态中 Delivery 为 unavailable、Cloud Sync 为 degraded，均为主动探测得到的真实运行状态，不影响上述架构能力完成结论，但必须在正式上线清单中处置。
