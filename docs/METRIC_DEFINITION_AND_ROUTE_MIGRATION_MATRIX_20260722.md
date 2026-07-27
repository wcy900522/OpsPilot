# OpsPilot V3.0 指标口径、页面责任与路由迁移矩阵

> 日期：2026-07-22（Asia/Shanghai）  
> 配套报告：`INFORMATION_ARCHITECTURE_COST_AND_K8S_VISUAL_AUDIT_20260722.md`  
> 用途：作为产品、前端、后端、数据和测试共同使用的实施基线  
> 边界：本文件同时保留目标口径和 2026-07-22 实施快照；指标表中的 E/A/N 表示数据能力状态，实际交付状态以第 12 节为准

## 1. 使用规则

### 1.1 状态标记

| 标记 | 含义 |
|---|---|
| E | 当前已有可复用的数据或接口 |
| A | 当前有明细数据，但需要新增聚合接口或修正公式 |
| N | 当前缺少可靠字段、跨域聚合或持久化结果，需要新增能力 |
| D | 计划弃用，只允许兼容旧链接，不再被新页面调用 |

实施状态使用“已完成 / 部分完成 / 待实施 / 兼容保留”四种明确表述，不使用“基本完成”“接近完成”等模糊结论。

### 1.2 页面责任标记

| 标记 | 含义 |
|---|---|
| O（Owner） | 指标定义、计算、权限和数据质量的唯一负责人 |
| S（Summary） | 只能显示面向处置的摘要或状态，不复制完整分析 |
| D（Drill-down） | 承载明细、筛选、解释和操作 |
| L（Link） | 只提供入口或待办数量，不能显示该领域的分析图表 |
| — | 不展示 |

### 1.3 全局口径规则

1. 同一个指标只能有一个 Owner；其他页面只能消费 Owner 返回的结果。
2. “0”“暂无数据”“未配置”“无权限”“同步失败”“不支持”必须是六种不同状态。
3. 所有时间范围使用左闭右开区间 `[start, end)`；用户界面默认时区为 `Asia/Shanghai`，数据库时间保留 UTC。
4. 百分比统一使用 `numerator / denominator * 100`；分母为 0 时返回 `null` 和 `not_applicable`，不返回 0%。
5. 金额必须同时带 `currency`、`amount_basis`、`statement_status` 和数据期间。
6. Dashboard 不拥有云资产、费用、监控、发布或 Kubernetes 的明细指标，只拥有跨域运营摘要。
7. 页面下钻必须携带与指标公式一致的筛选条件，禁止数字与下钻列表数量不一致。

## 2. 页面责任矩阵

| 数据/任务领域 | 运维驾驶舱 | CMDB | 云资源 | 应用与业务 | FinOps 云成本 | 容器平台 | 可观测性 | 自动化 | 主机运维 |
|---|---|---|---|---|---|---|---|---|---|
| 跨域异常、失败任务、待办 | O/D | L | L | L | L | L | L | L | L |
| 资产唯一身份与档案 | S | O/D | D | L | L | L | L | L | D |
| 云产品结构、地域、状态 | — | S | O/D | L | L | — | L | L | L |
| 云资源生命周期与漂移 | S | L | O/D | L | L | — | L | L | L |
| 业务系统、应用、环境主数据 | — | S | L | O/D | D | L | L | L | L |
| 资源归属关系 | S | O/D | S | O/D | D | L | L | L | L |
| 费用、账单、预算、分摊 | L（仅预算预警项数） | — | — | L | O/D | — | — | — | — |
| Kubernetes 实时资源 | S | L | L（仅集群资产） | L | — | O/D | D（指标） | L | L |
| 指标、告警、日志与 SLA | S | L | L | L | L | L | O/D | L | L |
| 流水线、发布、回滚 | S | — | — | L | — | L | L | — | — |
| 自动化作业与执行 | S | L | L | L | — | L | L | O/D | L |
| SSH/RDP/文件/会话审计 | S | L | L | — | — | — | L | L | O/D |

### 2.1 页面硬边界

| 页面 | 必须展示 | 可以显示摘要 | 禁止展示 |
|---|---|---|---|
| `/dashboard` 运维驾驶舱 | 活动告警、失败同步、失败变更、失败自动化、K8s 异常、服务健康、事件流 | 待治理事项数、预算预警项数 | 费用金额、厂商占比、资源类型/地域分布、资源明细表 |
| `/cmdb/assets` 资产台账 | 资产身份、业务归属、责任人、关系、数据质量 | 云资源当前状态 | 费用分析、生命周期按钮矩阵 |
| `/cloud-resource-center/overview` 云资源概览 | 资源结构、状态、地域、账号、标签、漂移、任务 | 应用归属覆盖率 | 金额、账单、预算、成本趋势 |
| `/finops/*` | 金额、账单、分摊、预算、效率、优化及数据质量 | 资源身份和应用归属证据 | 云资源生命周期操作 |
| `/kubernetes/overview` | 多集群健康、容量、工作负载、Events、下钻 | Prometheus/Metrics API 数据状态 | 与资源健康无映射的装饰性 3D |

## 3. 指标口径矩阵

### 3.1 运维驾驶舱指标

运维驾驶舱已经使用专用聚合接口，不由浏览器并发拼接领域接口。严重告警在 `dashboard_service.get_operations_summary` 中同时过滤活动状态与 `critical/fatal`，不再复用旧的宽口径统计。

| ID | 指标 | 目标公式 | 时间窗 | 唯一 Owner/真实来源 | 状态 | 驾驶舱表达与下钻 |
|---|---|---|---|---|---|---|
| OPS-001 | 活动告警 | `count(monitor_alert where status in firing,active and not deleted)` | 实时 | 可观测性；`monitor_alert` | E | 数字+严重度；下钻 `/monitoring/alerts?status=firing,active` |
| OPS-002 | 严重活动告警 | OPS-001 条件再加 `severity in critical,fatal` | 实时 | 可观测性；`monitor_alert` | E | 红色待办；驾驶舱聚合已按活动状态过滤 |
| OPS-003 | 24h 云同步失败 | `count(sync_tasks where status=failed and start_time>=now-24h)` | 24h | CMDB 同步；`sync_tasks` | E | 数字+最近失败账号；下钻 `/cmdb/sync-tasks?status=failed` |
| OPS-004 | 云资源任务积压 | `count(cloud_resource_task where status in queued,running)` | 实时 | 云资源；`cloud_resource_task` | E | 队列状态；下钻 `/cloud-resource-center/tasks?status=queued,running` |
| OPS-005 | 24h 云资源操作失败 | `count(cloud_resource_operation where status=failed and created_at>=now-24h)` | 24h | 云资源；`cloud_resource_operation` | E | 失败操作；下钻 `/cloud-resource-center/operations?status=failed` |
| OPS-006 | 24h 自动化执行失败 | `count(automation_execution where status=failed and created_at>=now-24h)` | 24h | 自动化；`automation_execution` | E | 数字+最近作业；下钻 `/automation/executions?status=failed` |
| OPS-007 | 发布失败/回滚 | 期间内失败发布数和回滚数分别返回 | 24h/7d | 交付；发布记录/`release_metrics` | A | 两个状态，不合并成成功率；下钻发布历史 |
| OPS-008 | 异常 Kubernetes 集群 | `count(cluster where connection/live overview unavailable)` | 最近一次观测 | 容器平台；集群实时探测 | A | 舰队接口已实时探测；驾驶舱摘要仍明确标记为 `stored_connection_status` |
| OPS-009 | 平台服务健康 | 云同步、Prometheus、K8s API、自动化 Worker、CI 集成逐项 `healthy/degraded/unavailable/unconfigured` | 1-5min | 各领域，驾驶舱聚合 | E/A | 已区分四态；K8s/CI 仍基于保存状态，非主动探测 |
| OPS-010 | 待办总数 | 活动严重告警+失败任务+待审批的分项返回，不直接求一个无解释总数 | 实时 | 驾驶舱聚合 | N | 分领域清单；点击进入来源领域 |
| OPS-011 | 预算预警项数 | `count(active budget alerts over threshold)`，不返回金额 | 当前账期 | FinOps | A | 仅链接提示；下钻 `/finops/governance` |
| OPS-012 | 运营事件流 | 按发生时间倒序聚合告警、变更、发布、自动化、K8s 事件，保留 `source_type/source_id` | 最近24h | 驾驶舱聚合 | A | 时间线；必须能跳回原始记录 |

### 3.2 CMDB 数据质量指标

当前存在旧 `application_resources` 与 FinOps 使用的 `application_resource_bindings` 两套资源归属关系。归属覆盖率上线前必须确定唯一关系模型并完成对账，不能让两个页面分别使用两套分母/分子。

| ID | 指标 | 目标公式 | 唯一 Owner/真实来源 | 状态 | 页面与约束 |
|---|---|---|---|---|---|
| CMDB-001 | 有效资产数 | `count(cloud_resources where inventory_state=active)` | CMDB；`cloud_resources` | E | CMDB 资产台账拥有；云资源可消费同一结果 |
| CMDB-002 | 资产归属覆盖率 | `active assets with confirmed active canonical binding / active assets` | CMDB/应用域；目标使用统一归属关系 | A | 必须先对账 `application_resources` 与 `application_resource_bindings` |
| CMDB-003 | 标签覆盖率 | `active assets with non-empty tags / active assets` | CMDB；`cloud_resources.tags` | E | 空对象和 NULL 都算未覆盖 |
| CMDB-004 | 地域完整率 | `active assets with non-empty region / active assets requiring region` | CMDB；`cloud_resources.region` | A | 全局资源类型需从分母排除 |
| CMDB-005 | 状态规范率 | `active assets whose status is in normalized dictionary / active assets` | CMDB；`cloud_resources.status` | A | 未知状态不能自动归为异常运行状态 |
| CMDB-006 | 同步新鲜度 | `now - max(sync_time)`，按账号/云厂商分别计算 | CMDB；`cloud_resources.sync_time` | E | 展示时长和阈值，不只显示“正常” |
| CMDB-007 | 24h 同步成功率 | `successful terminal sync tasks / all terminal sync tasks` | CMDB；`sync_tasks` | E | queued/running 不进入分母 |
| CMDB-008 | 失联资产数 | `count(inventory_state=missing)`，同时返回 `missing_since` 分段 | CMDB；`cloud_resources` | E | 不与 stopped 混为一类 |
| CMDB-009 | 24h 新发现资产 | `count(first_seen_at>=now-24h)` | CMDB；`cloud_resources.first_seen_at` | E | `first_seen_at` 已独立持久化；`created_time` 仍只表示云端创建时间 |
| CMDB-010 | 重复身份冲突 | 同一供应商原生资源被映射到多个标准身份的冲突数 | CMDB 对账任务 | N | 现有唯一键只保证账号+类型+实例ID内不重复 |

### 3.3 云资源经营与治理指标

| ID | 指标 | 目标公式 | 唯一 Owner/真实来源 | 状态 | 页面与约束 |
|---|---|---|---|---|---|
| CR-001 | 纳管资源 | 直接消费 CMDB-001，不重新写 SQL | CMDB 提供，云资源展示 | A | 保证 CMDB 与云资源数字一致 |
| CR-002 | 运行/停止/异常 | 按标准状态字典分组；异常为未识别或供应商异常状态 | 云资源；`cloud_resources.status` | E | 只在云资源中心完整展示 |
| CR-003 | 厂商分布 | `group by cloud_type` on active assets | 云资源；`cloud_resources` | E | 首页禁止展示 |
| CR-004 | 产品类型分布 | `group by normalized resource_type` on active assets | 云资源；`cloud_resources` | E | 保留标准类型与供应商原类型映射 |
| CR-005 | 地域分布 | `group by cloud_type,region` on active regional assets | 云资源；`cloud_resources` | E | 不把不同云同名 region 自动合并 |
| CR-006 | 标签治理缺口 | `count(active and tags null/empty)` | 消费 CMDB-003 | E | 下钻标签管理 |
| CR-007 | 漂移资源数 | 最近一次对账结果为 drifted 的资源数 | 云资源对账结果 | N | 当前 drift 响应未形成可靠的最新汇总事实，需持久化最近结果 |
| CR-008 | 待执行生命周期任务 | `count(task status in queued,running)` | 云资源；`cloud_resource_task` | E | 与 OPS-004 同一 Owner 结果 |
| CR-009 | 24h 操作成功率 | `successful terminal operations / all terminal operations` | 云资源；`cloud_resource_operation` | E | pending 不进入分母 |
| CR-010 | Provider 健康 | 每个 Provider/账号最近连接检查状态和时间 | 云资源 Provider 注册与检查 | A | Provider 未配置与连接失败分开显示 |
| CR-011 | 资源归属覆盖率 | 直接消费 CMDB-002 | CMDB/应用域 | A | 云资源只能显示摘要并下钻 CMDB |
| CR-012 | 费用 | 不定义 | FinOps | — | 云资源页面、接口响应和菜单中禁止展示金额 |

### 3.4 FinOps 费用指标

费用统一使用 `CloudCostLineItem + CloudBillSnapshot` 事实链路。当前 `billing_date` 是字符串、金额是 `Float`（`backend/app/models/finops.py:133-164`）；日统计与财务精度验收前需要完成日期和金额模型演进。

| ID | 指标 | 目标公式 | 粒度/时间 | 唯一 Owner/真实来源 | 状态 | 约束 |
|---|---|---|---|---|---|---|
| FIN-001 | 日费用 | `sum(selected amount_basis)` by `billing_date,cloud,currency` | 日 | FinOps；`cloud_cost_line_items` | E | 仅聚合真实账单日期；不可用时返回不可用，不平均月费用 |
| FIN-002 | 月费用 | 同币种、同口径的日/明细金额按自然月求和 | 月 | FinOps | E | 接口返回数据完整度与回退信息 |
| FIN-003 | 年费用 | 同币种、同口径的月/明细金额按自然年求和 | 年 | FinOps | E | 当前定义为自然年 |
| FIN-004 | 各云日/月/年费用 | FIN-001/002/003 再按 `cloud_type` 分组 | 日/月/年 | FinOps | E | 不支持日粒度时 `available=false`，不是 0 |
| FIN-005 | 期间费用变化 | `(current-comparison)/comparison*100` | 日环比/月环比/年同比 | FinOps | E | comparison=0 时返回 null |
| FIN-006 | 多云费用占比 | 单云同币种金额/全部云同币种金额 | 期间 | FinOps | E | 当前按所选币种统计，不跨币种直接相加 |
| FIN-007 | 已归属费用 | 最新正式分摊批次的 `allocated_amount` | 账期 | FinOps；allocation run/results | E | 不能混用待确认绑定 |
| FIN-008 | 未归属费用 | `total_amount-allocated_amount`，以不可变分摊批次为准 | 账期 | FinOps | E | 不在 Dashboard 展示金额 |
| FIN-009 | 归属覆盖率 | `allocated_amount/total_amount` | 账期 | FinOps | E | 返回计算版本和批次时间 |
| FIN-010 | 预算执行率 | `actual/budget` by scope and cycle | 账期 | FinOps；budgets + allocation | E | actual 必须与预算 scope 一致 |
| FIN-011 | 费用数据完整度 | 已成功账号/应同步账号、明细数、最新账单日、快照状态组合返回 | 账期/云 | FinOps；line items/snapshots/tasks | E/A | 分析接口已返回缺失日期、缺失金额口径和回退；账号级同步证据继续沿用现有任务页 |
| FIN-012 | 月末预测 | 明确模型版本产生的预测值 | 月 | FinOps | E/A | 与实际费用使用不同系列和 `forecast=true` |
| FIN-013 | 可节省金额 | 开放建议的估算节省额与已验证节省额分别求和 | 账期 | FinOps；recommendations | E | 估算与已验证不能合并 |
| FIN-014 | 汇率折算金额 | `original_amount * rate`，保存 rate/source/date | 日/月/年 | FinOps；目标汇率快照 | N | 无汇率快照时禁止跨币种总计 |

### 3.5 Kubernetes 态势指标

当前已新增 `/api/kubernetes/overview` 多集群实时聚合；单集群兼容接口仍保留 Nodes、Namespaces、Pods 三项计数。舰队接口实时汇总 Node、Namespace、Pod、Deployment、StatefulSet、DaemonSet、Service、Ingress 和 PVC，并按访问授权裁剪。

| ID | 指标 | 目标公式 | 唯一 Owner/真实来源 | 状态 | 视觉与下钻 |
|---|---|---|---|---|---|
| K8S-001 | 接入集群数 | 当前用户有权限查看的有效集群数 | 容器平台；集群配置+访问授权 | E | 舰队总览按当前用户授权过滤 |
| K8S-002 | 健康集群数 | API 可达且集群关键探测成功的集群数 | 容器平台实时探测 | E | 返回 `healthy/unavailable/disabled`、错误和观测时间 |
| K8S-003 | Ready Node | `Ready=True` Node / 可见 Node | Kubernetes API | A | 当前舰队返回 Node 总量；Ready 比例由 Node 实时列表承载 |
| K8S-004 | Pod Phase | Running/Pending/Failed/Unknown/Succeeded 分组 | Kubernetes API | A | 当前舰队返回 Pod 总量；Phase 分组由 Pod 实时列表承载 |
| K8S-005 | 高重启 Pod | 期间内容器 restart 增量超过阈值的 Pod | K8s API/Prometheus | N | 右侧风险列表；必须定义窗口和阈值 |
| K8S-006 | 不可用工作负载 | Deployment/StatefulSet 等 `desired-ready > 0` | Kubernetes API | N | 工作负载簇告警；下钻资源详情 |
| K8S-007 | Warning Events | `type=Warning` 且 event_time 在窗口内 | K8s API/事件历史 | E/A | 1h/24h 分开；下钻 Events |
| K8S-008 | CPU 使用率 | `usage / allocatable`，集群和 Node 分别聚合 | Metrics API/Prometheus | A | 显示 source、observed_at 和降级原因 |
| K8S-009 | CPU 申请率 | `sum(requests.cpu)/sum(allocatable.cpu)` | Kubernetes API | N | 与使用率并列，不能混为“CPU” |
| K8S-010 | 内存使用率 | `usage / allocatable` | Metrics API/Prometheus | A | 与 CPU 使用同一时间口径 |
| K8S-011 | 内存申请率 | `sum(requests.memory)/sum(allocatable.memory)` | Kubernetes API | N | 支持 Namespace 下钻 |
| K8S-012 | Pending PVC | `count(PVC phase=Pending)` | Kubernetes API | N | 存储风险；下钻 PVC |
| K8S-013 | 无后端 Service | 无可用 EndpointSlice/Endpoints 的 Service 数 | Kubernetes API | N | 网络风险；排除 ExternalName 等不适用类型 |
| K8S-014 | 指标数据状态 | `available/source/observed_at/error` | 容器平台 | N | 未安装 Metrics 不显示为 0% |

## 4. 页面到指标的最终分配

| 页面 | 主指标 | 辅助摘要 | 不允许调用 |
|---|---|---|---|
| 运维驾驶舱 | OPS-001 至 OPS-012 | CMDB-007、K8S-002、FIN 预算预警项数 | `/dashboard/cost`、云资源分布类 Dashboard API |
| CMDB 资产台账/质量 | CMDB-001 至 CMDB-010 | CR-010 Provider 状态 | 任意费用 API |
| 云资源概览 | CR-001 至 CR-011 | CMDB-002/003 的 Owner 结果 | Dashboard 费用、Cloud Resource Cost、FinOps 金额 API |
| FinOps 成本总览/费用分析 | FIN-001 至 FIN-014 | CMDB 资产身份和归属证据 | Provider 实时月费用直接查询 |
| Kubernetes 舰队/单集群概览 | K8S-001 至 K8S-014 | OPS 活动告警关联数 | CMDB 同步库存代替实时 K8s 数量 |

## 5. 前端路由迁移原则

1. 纯名称变化不改 URL：降低收藏、通知、审计链接和 E2E 测试的迁移成本。
2. 只有重复功能和错误归类才迁移到新的唯一 canonical route。
3. 旧路径至少保留一个正式版本，使用隐藏 redirect；迁移期采集旧路径访问量。
4. 查询参数必须进入 allowlist，重定向时只透传已定义参数。
5. 由于当前菜单从 Vue Router 自动生成（`frontend/src/composables/useMenus.ts`），建议增加导航分组元数据或独立菜单清单，使“可观测性”等导航分组不强迫所有稳定 URL 改名。
6. Route name 同样需要兼容；代码内优先使用 route name，而不是散落硬编码路径。

## 6. 一级导航映射

| 当前菜单 | 当前基路径 | 目标菜单 | 目标基路径 | URL 策略 | 优先级 |
|---|---|---|---|---|---|
| 资源总览 | `/dashboard` | 运维驾驶舱 | `/dashboard` | 保留路径，仅更名和重做内容 | P0 |
| CMDB管理 | `/cmdb` | CMDB | `/cmdb` | 保留 | P0 |
| 云资源中心 | `/cloud-resource-center` | 云资源 | `/cloud-resource-center` | 保留 | P0 |
| 应用中心 | `/applications` | 应用与业务 | `/applications` | 保留；业务主数据迁移另立项目 | P1 |
| 云成本治理 | `/finops` | FinOps 云成本 | `/finops` | 保留 | P0 |
| CI/CD中心 | `/cicd` | 交付中心 | `/cicd` | 保留 | P1 |
| Kubernetes中心 | `/kubernetes` | 容器平台 | `/kubernetes` | 保留 | P1 |
| 监控中心 | `/monitoring` | 可观测性/监控 | `/monitoring` | 保留 URL，通过导航分组归类 | P1 |
| 日志中心 | `/log-center` | 可观测性/日志 | `/log-center` | 保留 URL，通过导航分组归类 | P1 |
| 自动化中心 | `/automation` | 自动化 | `/automation` | 保留基路径、收敛重复子路由 | P1 |
| 运维中心 | `/operations` | 主机运维 | `/operations` | 保留基路径 | P1 |
| 系统管理 | `/system` | 平台管理 | `/system` | 保留 | P1 |

## 7. 重复/错误归类路由迁移表

### 7.1 P0 路由

| 当前路径 | 当前页面/问题 | 目标 canonical route | 迁移方式 | 权限与参数 |
|---|---|---|---|---|
| 无 | 已补跨产品统一资源下钻入口 | `/cloud-resource-center/resources` | 已新增标准路由；资源类型可选 | `cloud_resource:view`；支持 `cloud_type/resource_type/region/status/inventory_state` |
| `/cloud-resource-center/costs` | 云资源中心旧成本分析 | `/finops/cost-analysis` | 已设 hidden redirect；不再加载 `Costs.vue` | 使用 `finops:cost_read`，透传兼容查询参数 |
| `/dashboard` 中费用模块 | 原页面内模块 | `/finops/cost-analysis` | 金额卡片已删除，仅保留 FinOps 快捷入口 | 目标页按 `finops:cost_read` 控制 |
| `/cloud-resource-center/monitoring` | 通用资源页，和监控中心职责重复 | `/monitoring/overview` | hidden redirect | 使用 `monitor:view`，不沿用 `cloud_resource:view` |
| `/cloud-resource-center/batch` | ECS 资源页的独立重复入口 | `/cloud-resource-center/ecs?mode=batch` | hidden redirect | 保留 `cloud_resource:batch`；`mode` allowlist |
| `/cloud-resource-center/lifecycle` | 与 `/tasks` 使用同一 `Tasks.vue` | `/cloud-resource-center/tasks?view=lifecycle` | hidden redirect | 保留 `cloud_task:manage`；`view` allowlist |

### 7.2 P1 路由

| 当前路径 | 问题 | 目标 canonical route | 迁移方式 | 备注 |
|---|---|---|---|---|
| `/log-center/fulltext` | 与 `/log-center/search` 使用同一页面 | `/log-center/search` | hidden redirect，透传查询条件 | 菜单只保留“日志检索” |
| `/automation/repository` | 五个脚本入口之一 | `/automation/scripts` | 将现路由作为 canonical 页面或新增别名 | 菜单名“脚本库” |
| `/automation/playbooks` | 同一 `Scripts.vue` | `/automation/scripts?type=ansible` | hidden redirect | 保留 script read 权限 |
| `/automation/shell` | 同一 `Scripts.vue` | `/automation/scripts?type=shell` | hidden redirect | 同上 |
| `/automation/python` | 同一 `Scripts.vue` | `/automation/scripts?type=python` | hidden redirect | 同上 |
| `/automation/powershell` | 同一 `Scripts.vue` | `/automation/scripts?type=powershell` | hidden redirect | 同上 |
| `/automation/inspection` | 同一 `Templates.vue` | `/automation/templates?type=inspection` | hidden redirect | 菜单只保留“作业模板”或“场景模板” |
| `/automation/healing` | 同一 `Templates.vue` | `/automation/templates?type=healing` | hidden redirect | 同上 |
| `/automation/deploy` | 同一 `Templates.vue` | `/automation/templates?type=deploy` | hidden redirect | 与交付中心“发布”通过链接关联，不复制发布流程 |
| `/automation/batch` | 同一 `Executions.vue` | `/automation/executions?view=execute` | hidden redirect | 执行权限独立判断 |
| `/automation/history` | 同一 `Executions.vue` | `/automation/executions?view=history` | hidden redirect | 查看权限 |
| `/automation/logs` | 同一 `Executions.vue` | `/automation/executions?view=logs` | hidden redirect | 日志作为执行详情/Tab |
| `/automation/statistics` | Overview 页面但名称为统计 | `/automation/overview` | hidden redirect | 新菜单“自动化概览” |
| `/operations/resources` | 与服务器管理名称接近 | `/operations/hosts` | hidden redirect | 主机资产 canonical |
| `/operations/management` | 与服务器资源平行重复 | `/operations/hosts?view=management` | hidden redirect | 若能力差异较大可先保留独立组件 |

### 7.3 保留路径、只调整菜单归类

| 路径 | 新菜单名称/归类 | 保留理由 |
|---|---|---|
| `/cloud-resource-center/kubernetes` | 云资源/K8s 集群资产 | 它是 `CloudResource(resourceType=K8S)` 台账，不等于实时容器平台 |
| `/cloud-resource-center/providers` | 云资源/云适配器 | Provider 能力配置不同于 `/cmdb/accounts` 的账号凭据 |
| `/cloud-resource-center/operations` | 云资源/任务与变更/操作记录 | 操作事实有独立对象和权限 |
| `/cloud-resource-center/history` | 云资源/任务与变更/资源变更 | 资源状态历史不同于用户操作日志 |
| `/cloud-resource-center/events` | 云资源/任务与变更/运营事件 | 跨源事件视图保留 |
| `/monitoring/*` | 可观测性/监控 | 保持现有 URL 和后端 API 一致 |
| `/log-center/*` | 可观测性/日志 | Loki 未配置时由能力状态控制菜单/页面状态，不伪造数据 |
| `/kubernetes/*` | 容器平台各分组 | 当前工作负载/网络/存储层级已经合理，只升级总览和视觉 |
| `/system/roles`、`/system/permissions` | 平台管理/访问控制 | 可在菜单中增加父分组，无需强制合并页面 |

## 8. 页面下钻路径矩阵

| 来源指标/组件 | 当前问题 | 目标路径 | 必须携带的筛选 |
|---|---|---|---|
| 云资源厂商分布 | 部分页面进入 CMDB 资产 | `/cloud-resource-center/resources` | `cloud_type` |
| 云资源地域分布 | 当前进入 `/cmdb/assets` | `/cloud-resource-center/resources` | `cloud_type,region` |
| 云资源状态分布 | 当前进入 `/cmdb/assets` | `/cloud-resource-center/resources` | `status` |
| 云资源类型分布 | 无统一下钻约束 | 对应 `/cloud-resource-center/{resource-type}` | `resource_type` |
| 驾驶舱活动告警 | 已由专用聚合接口输出 | `/monitoring/alerts` | `status,severity,time_range` |
| 驾驶舱同步失败 | 当前仅页面内列表 | `/cmdb/sync-tasks` | `status=failed,start_time_from` |
| 驾驶舱 K8s 异常 | 已提供容器平台入口；驾驶舱仍使用保存状态 | `/kubernetes/overview` | `health=unhealthy` 待驾驶舱实时聚合后透传 |
| FinOps 云厂商费用 | 已有统一分析页 | `/finops/cost-analysis` | `cloud_type,start_date,end_date,granularity,currency,amount_basis` |
| K8s Node/Namespace/Pod 图形 | 已升级为可下钻 2.5D 聚合视图 | 对应现有资源路由 | `cluster_id`，Namespace/状态按点击对象附加 |

`/cloud-resource-center/resources` 应作为统一的云资源下钻 canonical path。现有 `Resources.vue` 需要支持 `resourceType` 可选；菜单可以不直接暴露“全部资源”，但图表、通知和跨模块链接统一使用该路径。具体产品菜单仍可保留 `/ecs`、`/rds` 等便捷入口。

## 9. 后端 API 迁移与弃用表

| 旧 API | 当前用途 | 目标 API | 迁移状态 | 下线条件 |
|---|---|---|---|---|
| `GET /api/dashboard/cost` | Dashboard 实时月费用 | `GET /api/finops/cost-analytics/summary` | D/P0 | 新页面零调用、旧调用监控连续一个版本为 0 |
| `GET /api/dashboard/products` | Dashboard 产品费用 | `GET /api/finops/cost-analytics/summary` 按 product 维度 | D/P0 | 同上 |
| `GET /api/cloud-resource-center/costs` | 旧成本列表 | `GET /api/finops/cost-line-items` | D/P0 | 导出、筛选和权限迁移完成 |
| `POST /api/cloud-resource-center/costs/sync` | 旧成本同步 | `POST /api/finops/costs/sync` | D/P0 | 七云同步验收完成 |
| `GET /api/cloud-resource-center/cost-summary` | 旧成本汇总 | `GET /api/finops/cost-analytics/summary` | D/P0 | 日/月/年对账完成 |
| `GET /api/dashboard/summary|cloud|types|regions|governance|trends` | 资产型 Dashboard | 领域接口+新驾驶舱聚合接口 | D/P0-P1 | 新 Dashboard 不再调用；云资源/CMDB 已承接所需指标 |
| 无 | 运维驾驶舱摘要 | `GET /api/dashboard/operations-summary` | E/P0 已实施 | 返回分项来源、观测时间和时间窗 |
| 无 | 运维事件流 | `GET /api/dashboard/activity-feed` | E/A/P1 已实施 | 已支持 source_type/source_id；发布与 K8s 事件尚未并入 |
| 无 | 平台服务健康 | `GET /api/dashboard/service-health` | E/A/P1 已实施 | 已区分四态；部分状态仍是配置态而非主动探测 |
| 无 | 日/月/年费用 | `GET /api/finops/cost-analytics/summary` | E/P0 已实施 | 已返回金额、币种、日期、口径与完整度 |
| 无 | 各云日/月/年矩阵 | `GET /api/finops/cost-analytics/providers` | E/P0 已实施 | 已按权限过滤账号和 Provider |
| `GET /api/kubernetes/clusters/{id}/overview` | 单集群三项计数 | 原路径扩展响应，保持兼容 | A/P1 | 旧字段保留，新增字段可独立降级 |
| 无 | 多集群舰队态势 | `GET /api/kubernetes/overview` | E/P1 已实施 | 已按权限过滤、并发上限 4、单集群故障隔离；未做长期缓存 |

### 9.1 API 弃用响应规范

迁移期旧 API 建议返回以下响应头，并在服务端记录调用方：

```text
Deprecation: true
Sunset: <计划下线日期>
Link: </api/finops/cost-analytics/summary>; rel="successor-version"
```

涉及 POST 的旧同步接口不能使用 HTTP 302/307 让浏览器自动重放；应在后端显式调用新服务或返回明确的迁移错误，避免重复创建账单同步任务。

## 10. 迁移执行顺序

### Phase 0：冻结口径

1. 由产品、运维、财务和研发确认本文件中的 Owner、公式和状态语义。
2. 确认 `application_resources` 与 `application_resource_bindings` 的最终归属模型。
3. 确认费用 `amount_basis`、币种和账单延迟表达。

### Phase 1：P0 数据与成本收口

1. 新增 Dashboard 聚合 API 和 FinOps cost analytics API。
2. 移除 Dashboard/云资源金额，云资源旧成本路由改为兼容跳转。
3. 修正云资源图表下钻，不再跳入同构 CMDB 列表。
4. 增加旧 API 调用监控与弃用响应头。

### Phase 2：菜单和重复路由收敛

1. 增加导航分组能力，名称变化不强制改变 URL。
2. 收敛日志、自动化、云资源重复路由。
3. 保留 hidden redirect，完成收藏、面包屑、通知链接和权限回归。

### Phase 3：Kubernetes 舰队与 2.5D

1. 新增多集群态势和扩展单集群概览。
2. 先完成真实指标、降级状态和下钻，再接入 2.5D 视觉。
3. 通过大集群性能和低性能设备降级验收。

## 11. 验收门禁

- 任一指标都能从页面追溯到本文件中的 ID、公式、Owner 和数据源。
- Dashboard、CMDB、云资源、FinOps 不再各自计算同名指标。
- 云资源页面的厂商、地域、状态和类型图表下钻后，筛选结果数量与图表一致。
- 全站费用金额仅来自 `/api/finops/*`，不存在 Provider 实时金额与入库账单混用。
- 日费用不可用时显示不可用；多币种无汇率时不显示跨币种总计。
- 旧前端路径均有兼容重定向且不产生循环；旧 POST API 不会重复执行。
- 未配置 Loki、Alertmanager、Metrics API 等能力时显示 `unconfigured`，不显示 0 或“正常”。
- Kubernetes 舰队总览只返回用户有权访问的集群，并允许从异常聚合下钻到真实集群/资源。
- 在删除任一旧路由/API 前，必须确认访问日志连续一个正式版本为 0，并完成 E2E 回归。

## 12. 2026-07-22 实施状态快照

| 工作包 | 状态 | 已交付 | 明确剩余边界 |
|---|---|---|---|
| 运维驾驶舱职责拆分 | 已完成 | 新驾驶舱、跨域摘要、事件流、服务四态；移除资产分布和费用 | K8s/CI 服务健康仍为保存状态，不是主动健康探测 |
| 云资源与 CMDB 区分 | 已完成 | 云资源经营视图、统一资源下钻、费用字段移除、首次发现与失联指标 | 漂移最新事实尚未持久化；应用归属双模型仍需专项对账 |
| FinOps 费用统一 | 已完成 | 日/月/年、各云矩阵、币种和金额口径、完整度与不可用状态 | 财务级 Decimal/日期字段及汇率快照仍是数据模型演进项 |
| 菜单名称与分组 | 已完成 | 一级菜单更名、云资源虚拟分组、日志/自动化/云资源重复入口收敛；调度计划已使用独立页面和真实 API | 无本轮遗留的假入口 |
| Kubernetes 舰队与视觉 | 已完成 | 权限范围内多集群实时聚合、失败隔离、集群切换、2.5D 资源空间和资源下钻 | CPU/内存、Pod Phase、Ready Node 等深层态势继续由资源页/监控域承载 |
| 旧接口兼容 | 兼容保留 | 旧费用 API 返回 `Deprecation` 与 successor `Link`，旧页面路由隐藏跳转 | 正式删除前必须采集一个版本调用量并完成 E2E 回归 |
| 自动化测试 | 已完成 | 后端全量 205 项、前端生产构建、真实浏览器 11 项全部通过 | Loki、Alertmanager 与正式 K8s 证书仍按用户约定后续验证 |
