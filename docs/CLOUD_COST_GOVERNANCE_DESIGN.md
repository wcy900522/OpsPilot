# 云成本与效率治理设计文档

## 1. 文档信息

| 项目 | 内容 |
| --- | --- |
| 模块名称 | 云成本与效率治理（Cloud Cost Governance / FinOps） |
| 目标用户 | 高管、财务、业务负责人、运维、平台管理员 |
| 依赖模块 | 应用中心、云资源中心、CMDB、云账号、同步任务、监控、审批、审计 |
| 覆盖云厂商 | 阿里云、腾讯云、华为云、百度智能云、火山引擎、京东云、UCloud |
| 非本期范围 | 天翼云费用接入、云资源自动采购、自动执行高风险变更 |

> 实施状态：阶段 1-5 的平台开发已完成，包括 P95/P99、夜间连续窗口、依赖/主备保护、预算主动通知、低风险白名单执行与回滚，以及 Provider/Prometheus 双层监控采集。迁移、接口、权限、页面、任务和验收方式见 [FINOPS_IMPLEMENTATION_STATUS.md](./FINOPS_IMPLEMENTATION_STATUS.md)。真实云账号联调与阶段 0 业务口径签署仍属于上线验收前置条件。

## 2. 背景与问题

现有平台已具备多云账号、资源发现和产品级当月费用能力，适合运维资产盘点。
但管理层需要回答的是业务经营问题，而不是资源类型问题：

1. 每个业务系统和部门花了多少钱，是否超预算。
2. 成本增长由业务增长、扩容、配置变化还是浪费造成。
3. 哪些资源闲置、低利用或无归属，可节省多少费用。
4. 优化建议由谁处理，是否产生了可验证的真实节省。

因此需要在资源层之上建立业务系统、应用、服务、成本归属、资源级费用和效率数据的统一治理层。

## 3. 目标与边界

### 3.1 业务目标

- 让高管在一个页面看到总成本、月末预测、预算偏差、异常、节省机会和责任进度。
- 让业务负责人看到自己业务系统、应用和环境的真实成本与资源效率。
- 让财务得到可追溯的账单、分摊、优惠、实付和未归属费用数据。
- 让运维根据证据执行低风险优化，并验证实际收益。

### 3.2 设计原则

1. 业务优先：默认按业务系统、应用、环境、成本中心展示，资源只作为下钻证据。
2. 单一资源事实源：云资源仍由 `cloud_resources` 和现有 Provider 同步维护，不复制资源数据。
3. 双关系模型：资源归属与费用分摊分开建模。
4. 可追溯：映射、账单、规则、建议和执行都保留时间版本、来源和审计记录。
5. 谨慎自动化：自动识别可执行，自动变更必须经过风险分级、审批和回滚设计。
6. 渐进交付：先形成成本可见、归属可管、浪费可查的闭环，再扩展预测和自动化。

### 3.3 非目标

- 不在第一期替代财务系统、ERP 或发票系统。
- 不强制应用创建时逐台录入资源。
- 不以命名推断结果直接进行正式成本分摊。
- 不在第一期自动关停生产资源或自动降配。

## 4. 产品信息架构

新增一级菜单：`云成本与效率治理`。

```text
云成本与效率治理
├── 经营驾驶舱
├── 业务成本
├── 账单与分摊
├── 资源效率
├── 优化闭环
└── 预算与治理配置
```

模块职责边界：

```text
应用中心：业务系统、应用、服务、环境、资源归属和期望架构
云资源中心：资源发现、资产详情、资源操作和云厂商同步
云成本与效率治理：账单、分摊、利用率、浪费、预算、建议和收益
```

### 4.1 经营驾驶舱

默认面向高管，提供：

- 本月成本、预算、预算偏差、月末预测和环比。
- 业务系统成本排行、云厂商占比和环境成本占比。
- 成本异常、未归属费用、低利用资源金额和可节省金额。
- 优化建议处理进度、已实现节省和逾期责任项。

筛选维度：时间、部门、业务系统、应用、环境、成本中心、云厂商。

### 4.2 业务成本

以业务系统和应用为主维度，支持下钻：

```text
总云成本 -> 部门/业务系统 -> 应用 -> 服务/组件 -> 资源和账单明细
```

应用详情在现有应用中心增加以下 Tab：

- 资源架构：期望组件、实际绑定资源和对账结果。
- 成本分析：趋势、产品构成、环境构成、云厂商构成和分摊依据。
- 资源效率：利用率、闲置、无主资源和异常。
- 优化建议：预估节省、负责人、审批、执行和收益验证。

### 4.3 账单与分摊

提供产品级、资源级、应用级、部门级和成本中心级费用查询。费用口径必须分列保存：

```text
原价、优惠、应付、实付、代金券、退款、欠费、币种、账期、出账状态
```

未归属费用和共享平台费用必须单独展示，不能静默丢弃或平均分摊。

### 4.4 资源效率与优化闭环

资源效率页面展示低利用、闲置、未绑定、无主、异常费用等资源。每条优化建议必须包含：

- 证据时间窗口和指标快照。
- 业务重要级别、环境、依赖和风险等级。
- 建议动作、预估月节省、负责人和截止时间。
- 审批、执行、回滚和后续账单收益验证。

## 5. 应用中心改造

现有应用中心已具有 `applications`、`environments`、`application_resources` 和应用拓扑模型。本设计在此基础上扩展，不创建平行应用域。

### 5.1 业务系统与应用模型

新增 `business_systems`：

| 字段 | 说明 |
| --- | --- |
| id / code / name | 唯一业务系统标识 |
| department / business_line | 部门和业务线 |
| owner_id | 业务负责人 |
| cost_center_code | 成本中心 |
| criticality | 业务等级和 SLA 等级 |
| status | active / inactive / archived |

`applications` 新增 `business_system_id`、`cost_center_code`、`criticality`、`lifecycle_status`。现有 `owner_id`、`department`、`business_line` 保留并作为兼容字段，逐步迁移到标准主数据。

### 5.2 服务和期望架构

新增 `application_services`，用于描述应用内可独立治理的服务或组件，例如 `payment-api`、`orders-db`、`payment-cache`。

新增 `application_resource_requirements`：

| 字段 | 说明 |
| --- | --- |
| application_service_id / environment_id | 所属服务和环境 |
| resource_type | ECS、RDS、Redis、K8S、LB、OSS 等 |
| role | web、api、primary-db、standby-db、cache、queue 等 |
| quantity / capacity_baseline | 期望数量和容量基线 |
| required | 是否为必须组件 |
| shared_allowed | 是否允许共享资源 |
| desired_spec | 期望规格或约束 JSON |
| status | draft / active / retired |

该表表达“期望架构”，不是云资源采购指令。实际资源由同步任务发现后再绑定。

### 5.3 实际资源绑定

扩展现有 `application_resources`，或新建兼容扩展表 `application_resource_bindings`。建议字段：

| 字段 | 说明 |
| --- | --- |
| application_id / application_service_id / environment_id | 业务归属 |
| cloud_resource_id | 统一资源库主键 |
| relation_role | 资源在服务中的角色 |
| ownership_type | dedicated / shared / platform |
| mapping_source | manual / tag / rule / inferred |
| confidence | confirmed / pending / inferred |
| valid_from / valid_to | 映射生效周期 |
| confirmed_by / confirmed_at | 人工确认审计 |

现有 `application_resources` 可继续承担基础绑定，新表承载成本、置信度和历史版本信息，降低迁移风险。

### 5.4 资源归属规则

自动匹配优先级：

```text
人工确认绑定
> 标准标签匹配
> 云账号/项目/资源组映射
> VPC、K8S Namespace、集群映射
> 命名规则推断
> 未归属
```

标准标签建议：

```text
ops:system=payment
ops:application=payment-core
ops:service=payment-api
ops:environment=prod
ops:owner=team-finance
ops:cost-center=CC-1001
```

标签和规则推断只能生成待确认映射；人工确认后才可作为正式成本分摊依据。

## 6. 费用与分摊模型

### 6.1 数据分层

```text
云厂商账单 API/SDK
  -> 原始账单快照（可追溯）
  -> 标准化账单明细
  -> 资源级费用
  -> 应用/服务/部门/成本中心分摊
  -> 驾驶舱与报表
```

保留现有 `cloud_resource_cost` 产品级汇总表，用于快速总览；新增资源级账单事实表 `cloud_cost_line_items`。

建议字段：

| 字段 | 说明 |
| --- | --- |
| account_id / cloud_type / billing_cycle | 云账号和账期 |
| provider_bill_id / resource_identifier | 云厂商账单和资源标识 |
| resource_id | 关联 `cloud_resources.id`，无法匹配时为空 |
| product / service / region | 产品、服务和地域 |
| original_amount / discount_amount | 原价和优惠 |
| payable_amount / paid_amount | 应付和实付 |
| coupon_amount / refund_amount / arrears_amount | 其他财务口径 |
| currency / billing_status | 币种和账单状态 |
| bill_date / raw_data | 日期和原始响应 |
| source_synced_at | 同步时间 |

### 6.2 分摊规则

新增 `cost_allocation_rules` 与 `cost_allocation_results`。

支持模式：

- `direct`：专属资源 100% 归属一个应用。
- `fixed_ratio`：按人工确认比例分摊共享资源。
- `tag_ratio`：按资源/账单标签匹配。
- `usage_ratio`：按 Namespace、CPU、存储量、请求量或流量分摊。
- `platform`：归入共享平台成本，暂不拆分。
- `unallocated`：无归属费用，进入治理队列。

分摊结果需版本化，历史账期不得被后续映射变化直接覆盖；允许显式重算并保留重算批次。

## 7. 利用率、浪费与建议引擎

### 7.1 监控采集

新增统一利用率指标表 `cloud_resource_metrics`，采集 CPU、内存、磁盘、网络、IOPS、连接数等时序或聚合指标。

优先使用 P95/P99 和连续窗口，不以平均值作为降配依据。建议统一采样粒度 5 分钟，日级聚合保留 13 个月，原始高频数据按监控成本策略保留。

### 7.2 第一批规则

| 规则 | 证据 | 建议动作 |
| --- | --- | --- |
| 长期关机仍计费 | 运行状态和账单 | 关停、释放或确认保留 |
| 未绑定 EIP/磁盘/LB | 资源关联为空 | 释放或标记保留 |
| 低利用计算实例 | CPU/内存 P95 连续低于阈值 | 降配、合并或定时启停 |
| 低利用数据库/缓存 | 连接数、CPU、内存、容量 | 降配或迁移规格 |
| 非生产环境夜间运行 | 环境标签和运行时段 | 定时启停 |
| 无主/无标签资源 | 映射与标签检查 | 分配负责人或释放 |
| 成本异常 | 日成本或月预测偏离基线 | 复核扩容、流量和账单 |

### 7.3 风险控制

生产、核心、主备、存在高峰利用率或依赖关系不完整的资源，默认只生成建议，禁止自动执行。建议按 `提示`、`需审批`、`可自动执行` 三个级别管理。

## 8. 接口设计

接口遵循现有 `/api` 前缀、统一响应体、RBAC 和审计日志规范。

### 8.1 应用中心扩展

```text
GET    /api/applications/{id}/cost-overview
GET    /api/applications/{id}/resource-reconciliation
GET    /api/applications/{id}/efficiency
GET    /api/applications/{id}/recommendations
POST   /api/applications/{id}/resource-requirements
PUT    /api/application-resource-bindings/{id}
POST   /api/application-resource-bindings/{id}/confirm
POST   /api/application-resource-bindings/auto-match
```

### 8.2 云成本与效率治理

```text
GET    /api/finops/executive-summary
GET    /api/finops/business-systems
GET    /api/finops/business-systems/{id}/costs
GET    /api/finops/cost-line-items
POST   /api/finops/costs/sync
POST   /api/finops/allocations/recalculate
GET    /api/finops/efficiency/findings
GET    /api/finops/recommendations
POST   /api/finops/recommendations/{id}/approve
POST   /api/finops/recommendations/{id}/execute
POST   /api/finops/recommendations/{id}/verify-savings
GET    /api/finops/budgets
POST   /api/finops/budgets
```

同步接口必须异步化并复用现有任务持久化、并发锁、历史记录和误删保护能力。

## 9. 权限与审计

新增权限域 `finops`：

```text
finops:overview
finops:cost:read
finops:cost:sync
finops:allocation:manage
finops:recommendation:read
finops:recommendation:approve
finops:recommendation:execute
finops:budget:manage
finops:governance:manage
```

权限范围：

- 高管：全局驾驶舱和汇总，不默认访问资源账单原始数据。
- 财务：账单、分摊、预算、导出和对账。
- 业务负责人：本人负责业务系统及应用的数据和建议。
- 运维：资源证据、建议执行与变更记录。
- 管理员：映射规则、标签规范、共享成本规则和权限。

所有映射确认、分摊重算、预算调整、建议审批、执行与收益验证写入审计日志。

## 10. 数据质量与运行机制

### 10.1 数据质量指标

- 资源归属率：已确认或有效规则匹配资源 / 活跃资源。
- 费用归属率：已分摊费用 / 总费用。
- 标签合规率：满足必填标签资源 / 应标资源。
- 账单匹配率：可关联资源账单 / 资源级账单。
- 建议验证率：已验证收益建议 / 已执行建议。

### 10.2 同步节奏

| 数据 | 建议节奏 | 说明 |
| --- | --- | --- |
| 云资源与标签 | 现有同步任务 | 保持现有增量、锁与误删保护 |
| 产品级费用 | 每日或按需 | 用于驾驶舱快速总览 |
| 资源级账单 | 每日增量，月末重对账 | 处理云厂商出账延迟和退款 |
| 利用率 | 5 分钟采样，日级聚合 | 依赖云监控或 Prometheus |
| 分摊结果 | 账单或映射变化后 | 保留计算批次和版本 |
| 推荐规则 | 每日 | 支持事件触发补算 |

## 11. 分期开发计划

### 阶段 0：治理口径确认

产出：业务系统编码、部门/负责人、成本中心、环境、共享成本、标签和节省认定规范。

验收：业务、财务、运维共同签署指标口径和标签字典。

### 阶段 1：应用中心与归属基础

内容：业务系统模型、应用扩展、服务组件、期望架构、资源绑定、标签匹配、未归属队列。

验收：至少 80% 活跃资源可以关联到应用、共享平台或未归属待办；映射支持人工确认与审计。

### 阶段 2：账单明细与成本分摊

内容：七家云资源级账单适配、账单快照、标准化费用事实表、直接归属、共享/未归属费用、分摊重算。

验收：产品级汇总可与云厂商账单核对；业务系统成本可下钻到资源或共享分摊依据。

### 阶段 3：经营驾驶舱与业务成本

内容：一级菜单、驾驶舱、业务系统成本页、应用成本 Tab、异常趋势和预算基础能力。

验收：高管可在一个页面查看成本、预测、异常、未归属和节省机会；业务负责人只能查看授权范围。

### 阶段 4：利用率与优化闭环

内容：监控采集、低利用/闲置规则、建议、审批、执行、收益验证。

验收：每条建议具备证据、风险、负责人、预估节省和执行审计；已执行建议可在后续账单中验证收益。

### 阶段 5：预测与自动化

内容：月末预测、预算预警、单位业务成本、跨云比价、低风险自动化优化。

验收：预算偏差提前预警；自动执行仅覆盖批准的低风险规则并支持回滚。

## 12. 验收标准

1. 七家云费用在统一页面可按云账号、产品、业务系统、应用、环境和成本中心查询。
2. 应用中心支持期望资源、实际绑定、自动匹配、人工确认和资源对账。
3. 共享资源和未归属资源/费用都有明确归属或治理状态。
4. 所有映射、分摊和建议操作可审计、可追溯、可按时间重算。
5. 高管驾驶舱可展示成本、预算、预测、异常、节省机会和处置进度。
6. 优化建议不对核心生产资源直接自动执行，审批、RBAC、并发锁和任务持久化有效。
7. 产品级总费用与各云账单口径可对账，差异有说明和处理状态。

## 13. 主要风险与应对

| 风险 | 应对 |
| --- | --- |
| 业务映射不完整 | 未归属治理队列、标签合规率和负责人考核 |
| 云账单存在延迟或调整 | 原始快照、账期重对账、账单状态和重算批次 |
| 共享成本分摊争议 | 规则版本化、平台成本单列、人工确认和可追溯证据 |
| 低利用误判 | 使用 P95/P99、业务等级、依赖关系和人工审批 |
| 财务数据泄露 | 金额权限范围、敏感原始账单脱敏、审计和导出控制 |
| 跨云字段差异 | 统一费用标准模型，保留厂商原始数据作为追溯依据 |

## 14. 开工前决策清单

1. 确认业务系统、应用、服务的层级定义和编码规则。
2. 确认部门、成本中心、负责人和环境主数据来源。
3. 确认标签规范、必填资源类型和标签回写权限。
4. 确认共享 K8S、网络、数据库、存储等成本的初始分摊规则。
5. 确认财务口径：应付、实付、优惠、退款和欠费如何在管理层报表中展示。
6. 确认低利用阈值、核心业务豁免、审批人和执行窗口。
