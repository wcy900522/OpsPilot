# OpsPilot V3.0 架构加固优先项完成报告

日期：2026-07-23  
范围：财务 Decimal/日期模型、驾驶舱主动健康快照、云资源漂移事实、应用资源归属模型统一、登录超时自动跳转  
部署形态：本地 Nginx + 本地 FastAPI/Uvicorn + Docker PostgreSQL

## 1. 结论

本轮四个优先架构项均已完成代码、数据库迁移、真实数据对账和测试验收。

同时关闭了登录会话过期后只能提示、不能自动退出的问题：所有 Axios 调用在收到 401 后统一清理 Pinia 与浏览器会话，并自动跳转登录页，无需用户手动退出。

“功能完成”不等于所有外部系统当前都健康。主动探测已真实识别：Kubernetes 和 Prometheus 健康，自动化 Worker 健康；云同步因部分 Provider 最近同步失败而降级，交付平台因 Jenkins 地址仅在 Docker 网络可见或域名不可解析而不可用。这些状态不再被保存的 `active` 状态掩盖。

用户明确暂停的 Loki、Alertmanager、Kubernetes API Server 正式证书生产验收仍保持暂停，不计入本轮完成声明。

## 2. 财务 Decimal 与日期模型

### 2.1 数据库模型

- `cloud_cost_line_items.billing_date`：`VARCHAR(32)` 改为 `DATE`。
- 账单、快照、分摊、预算、推荐收益及产品级费用金额：统一为 `NUMERIC(30,12)`。
- 分摊比例、预算阈值：统一为 `NUMERIC(12,8)`。
- 产品级费用表 `cloud_resource_cost.amount` 已补充迁移，不再遗留 `double precision`。
- 未知账单日期格式会使迁移失败，不会静默转为 `NULL`。

迁移：

- `0045_finance_decimal_date`
- `0046_product_cost_decimal`

### 2.2 服务计算链

以下路径内部累计、比例和差额计算已改为 `Decimal`，只在 JSON 展示边界按口径舍入：

- 资源账单同步与成本分析
- 固定比例、用量比例和资源绑定分摊
- 业务系统、环境、云厂商费用汇总
- 预算阈值、月末预测、环比
- 推荐预计收益、账单核验收益
- 产品汇总与资源明细账单对账
- 分摊历史快照直接从 12 位 Decimal 分摊证据汇总，不复用两位展示金额

生产数据迁移对账：

- 资源账单 5 条，迁移前后总额均为 `127.0400060298`。
- 微额 `0.0000060298` 迁移后保存为 `0.000006029800`。
- 产品费用 11 条，迁移前后总额均为 0，类型由 `double precision` 改为 `numeric`。

## 3. 驾驶舱主动健康快照

### 3.1 架构

新增 `platform_health_snapshots`，以 `service_key` 唯一保存最新主动观测：

- `status`
- `source`
- `detail`
- `observed_at`
- `expires_at`
- `latency_ms`
- `error`
- `payload`

调度器每 60 秒探测，快照 TTL 为 150 秒。应用启动后立即异步执行首轮探测。Dashboard 请求只读快照，不在首页请求中直接访问外部系统。

### 3.2 真实探测来源

| 服务 | 来源 |
|---|---|
| Kubernetes | `GET /version`，经 `KubernetesGateway` |
| Prometheus / VictoriaMetrics | `/api/v1/status/runtimeinfo` |
| CI/CD | 各 Provider `test_connection()` |
| 多云同步 | Scheduler Worker 心跳 + 每账号最近 `SyncTask` |
| 自动化 | Scheduler Worker 心跳 + 启用计划和最近执行事实 |

快照缺失返回 `unknown`，未配置返回 `unconfigured`，部分失败返回 `degraded`，全部失败返回 `unavailable`；快照过期后不能继续显示健康，而是返回 `degraded` 和 `freshness=stale`。

迁移：`0047_platform_health_snapshots`。

最终实测：

| 服务 | 状态 | 说明 |
|---|---|---|
| Kubernetes | healthy | API Server `/version` 返回 200 |
| Monitoring | healthy | Prometheus runtime API 返回 200 |
| Automation | healthy | 调度 Worker 心跳正常 |
| Cloud Sync | degraded | 部分云 Provider 最近同步结果失败 |
| Delivery | unavailable | Jenkins 地址对宿主机后端不可解析/不可达 |

## 4. 云资源漂移最新事实

### 4.1 数据模型

新增：

- `cloud_resource_drift_fact`：每个 `cloud_resource_id` 唯一的最新事实。
- `cloud_resource_drift_observation`：每次扫描的追加式证据。

事实包含状态、差异数量、期望/实际状态 SHA-256、结构化差异、观测时间、来源、扫描批次和错误。

状态明确区分：

- `matched`
- `drifted`
- `unavailable`

迁移：`0048_cloud_resource_drift_facts`。

### 4.2 一致消费

- `/cloud-resource-center/drift` 实时读取 Provider 后先持久化，再返回同一事实。
- 云资源概览的漂移数量、不可用数量、覆盖数、过期数和最新观测时间来自最新事实表。
- 云资源列表支持 `drift_status` 筛选，列表列展示事实状态和观测时间。
- 手工 reconcile 先记录变更前差异证据，应用上游状态后把最新事实更新为 `matched`，同时保留追加式历史和资源变更历史。

真实验证：对阿里云 ECS `i-2ze5hwsx713vdv9no041` 执行单资源只读 OpenAPI 扫描，结果 `matched`，生成 1 条最新事实和 1 条观测证据，概览立即读取到事实覆盖数 1。

## 5. 应用资源归属模型统一

### 5.1 生产库对账

迁移前：

- 旧 `application_resources`：0 条。
- canonical `application_resource_bindings`：60 条有效记录。
- 60 条均属于应用 4、环境 2，没有单边遗留或冲突。

### 5.2 统一结果

- 云资源归属唯一 canonical：`application_resource_bindings`。
- Kubernetes 运行时关系 canonical：新表 `application_runtime_bindings`。
- 旧 `application_resources` 仅保留兼容和迁移来源；应用服务和云资源拓扑不再读写该表。
- 两个 canonical 模型均保留 `legacy_application_resource_id`，支持其他环境无损追踪旧 ID。
- 应用中心创建云绑定直接写 canonical，并生成确认人、确认时间、有效期和分摊比例。
- 云资源解绑使用 `valid_to` 关闭关系，不物理删除财务归属历史。
- K8s 绑定写入运行时关系表；解绑接口使用 `binding_source` 消除跨表自增 ID 冲突。

迁移：`0049_app_resource_unify`。

生产验证：

- 旧表 0 条。
- canonical 有效云绑定 60 条。
- 运行时绑定 0 条（当前无历史 K8s 应用绑定）。
- 应用 4 服务层返回 60 条 `binding_source=cloud`。
- 应用拓扑返回 62 节点、61 边。

## 6. 登录超时自动跳转

根因是封装 Axios 的 401 拦截器使用了不存在的小写路由名 `login`，实际路由名为 `Login`；Token 虽被清理，但路由跳转可能失败。同时原生 Axios 与封装 Axios 各自维护失效逻辑，存在 Store 和 Storage 状态不同步风险。

修复结果：

- 新增共享 `authSession` 会话失效处理。
- 原生 Axios 与封装 Axios 统一清理 `opspilot_token`、用户缓存和 Pinia Auth Store。
- 统一按 `/login?redirect=<原访问路径>` 跳转，重新登录后可返回原页面。
- 并发 401 共用一次跳转任务，避免重复提示和重复导航。
- 路由守卫在刷新页面且无有效 Token 时直接进入登录页，并保留目标路径。

Playwright 使用真实登录后拦截业务 API 返回 401，已验证自动跳转、Token 清除和登录页渲染。

## 7. 数据库迁移与备份

PostgreSQL 当前版本：`0049_app_resource_unify (head)`。

迁移前备份：

- `backups/pre_finance_decimal_date_20260722.dump`
- `backups/pre_product_cost_decimal_20260723.dump`
- `backups/pre_platform_health_20260723.dump`
- `backups/pre_cloud_drift_facts_20260723.dump`
- `backups/pre_application_ownership_unification_20260723.dump`

所有迁移使用 PostgreSQL 事务 DDL。`0049` 首次因 revision ID 超过 Alembic 版本列 32 字符限制而整体回滚；确认无残留后缩短为 `0049_app_resource_unify` 并成功应用。

## 8. 验证结果

| 验证项 | 结果 |
|---|---|
| FinOps 专项 | `20 passed`，含微额账单与微额分摊历史无损测试 |
| 主动健康、漂移、归属专项 | `58 passed`；新增 canonical 驾驶舱归属定向测试通过 |
| 后端全量 pytest | `209 passed in 152.03s` |
| 前端生产构建 | 通过，2484 modules transformed |
| Playwright 最终全量 | `14 passed (3.0m)` |
| 登录过期自动跳转 | 401 实测通过，自动进入登录页并清除 Session Token |
| Kubernetes `/version` 主动探测 | 200 |
| Prometheus runtime 主动探测 | 200 |
| 云资源单资源漂移扫描 | matched，事实与历史均落库 |
| canonical 应用归属实库读取 | 60 条 |
| `git diff --check` | 通过 |

Chromium 缓存保留，未清理或重新下载。

## 9. 当前真实风险与后续入口

### 9.1 已暂停

- Loki 生产验收
- Alertmanager 生产验收
- Kubernetes API Server 正式证书生产验收

待用户补齐环境后继续，不以跳过方式计为完成。

### 9.2 外部运行环境待处理

- Delivery 主动探测显示 Jenkins 地址仅在 Docker 网络可见或 DNS 不可解析。应把 CI 平台地址改为宿主机 FastAPI 可访问的 URL。
- Cloud Sync 主动快照显示部分 Provider 最近同步失败。应按快照错误详情处理不支持地域或 Provider API 兼容问题。
- 漂移事实目前仅覆盖已实际执行检查的资源；生产运营应制定周期扫描批次和观测历史保留策略，再逐步把覆盖率提升到全部纳管资源。

这些问题现在均以真实状态、错误和观测时间暴露，不再以假健康或空成功掩盖。
