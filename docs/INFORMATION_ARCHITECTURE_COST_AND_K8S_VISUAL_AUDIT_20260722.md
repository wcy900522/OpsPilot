# OpsPilot V3.0 信息架构、云成本与 Kubernetes 视觉专项评估报告

> 评估日期：2026-07-22（Asia/Shanghai）  
> 评估性质：源码、接口、数据模型与实际调用链审计  
> 本轮边界：仅形成评估与设计建议，未修改路由、页面、API、模型或数据库

配套落地矩阵：[指标口径、页面责任与路由迁移矩阵](METRIC_DEFINITION_AND_ROUTE_MIGRATION_MATRIX_20260722.md)

## 1. 执行结论

本次提出的四项优化均有必要，其中“资源总览与云资源中心区分”和“费用统一归入云成本治理”应作为同一轮信息架构整改处理，不能只调整页面标题或隐藏菜单。

当前的核心问题不是两个页面偶然长得相似，而是它们都围绕同一份 `cloud_resources` 资产数据展示资源总数、运行/停止、资源类型、云厂商和地域分布；费用又同时存在 Dashboard 实时查询、云资源中心成本表和 FinOps 资源级账单三套入口与口径。继续叠加图表只会放大认知重复和金额不一致风险。

建议采用以下明确定位：

| 区域 | 唯一定位 | 应展示 | 明确禁止 |
|---|---|---|---|
| 运维驾驶舱（现“资源总览”） | 跨域运营指挥与今日处置 | 活跃告警、失败任务、同步异常、变更风险、平台服务健康、待办、运营事件 | 资源类型分布、云厂商占比、地域资产分布、费用 |
| CMDB | 资产台账、业务归属和数据质量 | 资产档案、账号、归属关系、同步质量、数据血缘 | 云资源生命周期操作、费用经营分析 |
| 云资源 | 多云资产查询与生命周期管理 | 资源结构、状态、地域、标签、拓扑、漂移、操作和任务 | 任何金额、账单或成本图表 |
| FinOps 云成本 | 全平台唯一财务入口 | 日/月/年费用、多云对比、账单、分摊、预算、效率和优化 | 从实时资源 API 临时拼接金额 |

Kubernetes 中心视觉升级建议采用“2.5D 等距资源拓扑 + 2D 管理工作台”的组合：3D/2.5D 只服务于集群总览、容量和拓扑，不替代资源表格、YAML、日志、Exec 等高密度管理界面。当前前端只有 ECharts，没有 Three.js 或 ECharts GL；当前概览 API 也只返回 Node、Namespace、Pod 三个数量，因此应先扩展可视化数据契约，再决定是否引入真正的 WebGL 依赖。

专项现状评分如下：

| 维度 | 当前评分 | 结论 |
|---|---:|---|
| 首页与云资源信息架构 | 48/100 | 职责高度重叠，需要重新定位 |
| 成本入口与口径一致性 | 52/100 | FinOps 基础完整，但旧成本链路尚未收口 |
| 菜单可发现性与归类 | 57/100 | 一级导航清晰，二级菜单过长且存在同页多入口 |
| Kubernetes 视觉表达 | 50/100 | 实时管理能力较强，总览仍是数字入口页 |
| 改造可实施性 | 88/100 | 后端基础和统一组件已具备，可分阶段低风险实施 |

## 2. 审计依据与调用链

本报告核对了以下真实实现：

- 首页：`frontend/src/views/Dashboard.vue`、`frontend/src/api/dashboard.js`、`backend/app/api/dashboard.py`、`backend/app/services/dashboard_service.py`。
- 云资源：`frontend/src/views/cloud-resource-center/Overview.vue`、`Costs.vue`、`frontend/src/api/cloudResourceCenter.js`、`backend/app/api/cloud_resource_center.py`、`backend/app/services/cloud_resource_center_service.py`。
- FinOps：`frontend/src/views/finops/Overview.vue`、`Billing.vue`、`frontend/src/api/finops.js`、`backend/app/api/finops.py`、`backend/app/services/finops_service.py`、`backend/app/models/finops.py`。
- 菜单：`frontend/src/router/index.ts`、`frontend/src/composables/useMenus.ts`、`frontend/src/layouts/DefaultLayout.vue`、`frontend/src/components/MenuItemRenderer.vue`。
- Kubernetes：`frontend/src/views/kubernetes/KubernetesOverview.vue`、`Clusters.vue`、`KubernetesResourceExplorer.vue`、`frontend/src/api/kubernetes.js`、`backend/app/api/kubernetes_center.py`。
- 前端依赖：`frontend/package.json`。

关键调用关系如下：

```text
Dashboard.vue
  -> /api/dashboard/summary|cloud|types|regions/operations|governance|trends
  -> dashboard_service
  -> cloud_resources / cloud_accounts / application_resources

Cloud Resource Overview.vue
  -> /api/cloud-resource-center/overview
  -> CloudResourceCenterService.overview
  -> cloud_resources / cloud_accounts / cloud_resource_costs

FinOps Overview/Billing.vue
  -> /api/finops/executive-summary|cost-line-items|billing-reconciliation|...
  -> FinOpsService
  -> cloud_cost_line_items / cloud_bill_snapshots / allocation / budget tables
```

## 3. 资源总览与云资源中心重复审计

### 3.1 重复证据

首页当前直接显示“多云资源总览”，说明文字也把云账号、资产分布、同步健康和成本列为目标（`frontend/src/views/Dashboard.vue:3-22`）。页面包含：

- 资源总数、运行中、停止、云账号等 KPI（`Dashboard.vue:25-39`、`Dashboard.vue:323-330`）。
- 资源类型和云厂商覆盖（`Dashboard.vue:41-81`）。
- 资源增长趋势、地域运行矩阵（`Dashboard.vue:84-128`）。
- 资产治理优先级、最近同步资源、同步状态（`Dashboard.vue:130-250`）。
- 当月总费用、各云费用和产品费用 Top 10（`Dashboard.vue:252-275`）。

云资源概览同时显示：

- 纳管资源、活跃账号、本月账单（`frontend/src/views/cloud-resource-center/Overview.vue:12-16`、`:157-161`）。
- 运行、停机、异常、无标签、快照和镜像（`:18-37`、`:163-170`）。
- 资源类型、云厂商、地域和状态分布（`:39-123`）。

后端也证实两者来自相同资产源。Dashboard 的总量、状态、云厂商和类型均查询 `CloudResource`（`backend/app/services/dashboard_service.py:48-125`）；云资源概览再次对 `CloudResource` 做同类统计（`backend/app/services/cloud_resource_center_service.py:248-285`）。

| 信息维度 | 首页 | 云资源概览 | 判定 |
|---|---|---|---|
| 资源总量 | 有 | 有 | 完全重复 |
| 运行/停止 | 有 | 有 | 完全重复 |
| 云账号数 | 有 | 有 | 高度重复，仅状态过滤略有差异 |
| 资源类型 | 有 | 有 | 完全重复 |
| 云厂商占比 | 有 | 有 | 完全重复 |
| 地域 | 地域运行矩阵 | 地域资源密度 | 同源近似表达 |
| 资产治理 | 六类治理项 | 异常、无标签 | 部分重复 |
| 最近同步 | 有 | 无 | 首页特有且适合运营态势 |
| 费用 | 有 | 有 | 不应出现在两者 |

### 3.2 目标页面设计

#### 运维驾驶舱

建议将“资源总览”更名为“运维驾驶舱”，首页回答三个问题：现在是否正常、什么需要处理、最近发生了什么。

推荐内容结构：

1. 今日态势：活动告警、失败同步、失败自动化、进行中发布、异常 K8s 集群、平台服务可用性。
2. 待处置队列：按 P0/P1/P2 排序的告警、失败任务、权限审批、成本预算预警的跳转项；成本只允许显示“预算预警 2 项”这类跨域事件，不显示金额。
3. 变更与事件时间线：发布、回滚、云资源操作、K8s 变更、自动化执行。
4. 平台服务健康：云同步、Kubernetes API、Prometheus、日志数据源、自动化 Worker、CI/CD 集成状态。
5. SLO/运营趋势：告警恢复时间、任务成功率、变更失败率、平台接口可用性。
6. 快捷入口：同步资源、查看告警、启动作业、进入集群、查看账单。

首页应移除资源类型、厂商占比、地域分布、资源增长、资源明细和所有费用模块。治理项如“公网暴露资产、无标签资产”应进入 CMDB 数据质量或云资源治理页；首页最多显示“待治理事项”数量并跳转，不复制分项图表。

#### 云资源概览

云资源概览专注回答“拥有哪些云资产、分布在哪里、处于什么生命周期、是否需要治理”。推荐保留：

- 纳管资产、24 小时新增、漂移/失联、待执行任务、标签覆盖率。
- 按计算、数据库、缓存、对象存储、网络、安全、存储等域的资产构成。
- 云厂商、账号、地域、生命周期状态分布。
- 标签覆盖、资源归属、漂移检查、拓扑和最近资源变更。
- 从图表直接进入已带筛选条件的真实资源列表。

“运行/停止”可以继续保留在云资源中心，因为首页整改后不再展示。云资源概览不得出现“本月账单”或任何费用指标。

#### CMDB

CMDB 与云资源也需要设定边界，否则首页整改后重复会转移到这两个模块：

- CMDB“资产台账”强调唯一资产记录、业务系统/应用/环境归属、责任人、数据质量和关系。
- 云资源“资源管理”强调云产品维度、实时/同步状态、生命周期操作和 Provider 能力。
- CMDB 资产详情可跳转云资源操作页；云资源详情可回链 CMDB 归属信息，但不复制完整页面。

## 4. 费用统一归入 FinOps 的评估

### 4.1 当前存在三套成本链路

| 入口 | 当前接口与数据源 | 特征 | 风险 |
|---|---|---|---|
| 首页云费用 | `/dashboard/cost` -> `provider.get_monthly_cost()` | 请求时逐账号调用厂商月费用接口（`dashboard_service.py:356-385`） | 响应慢、受单账号权限影响、与入库账单刷新时间不同 |
| 云资源成本 | `/cloud-resource-center/costs`、`/cost-summary`；概览读取 `CloudResourceCost` | 旧云资源中心账期汇总 | 与 FinOps 资源级账单并行维护 |
| FinOps | `/finops/executive-summary`、`/cost-line-items` 等 -> `CloudCostLineItem`、`CloudBillSnapshot` | 有账单快照、资源明细、分摊、预算和审计 | 是最适合作为唯一事实源的实现 |

Dashboard 公开了费用和产品接口（`backend/app/api/dashboard.py:102-121`）；云资源中心也公开成本列表、同步和汇总接口（`backend/app/api/cloud_resource_center.py:183-250`）；FinOps 另有完整的账单同步、明细、对账和分摊接口（`backend/app/api/finops.py:45-86`、`:142-225`）。因此仅移除两个前端卡片仍不足以消除口径风险。

### 4.2 收口原则

1. `CloudCostLineItem` 作为资源级费用事实，`CloudBillSnapshot` 作为原始凭证，FinOps 分摊结果作为业务归属事实。
2. 首页和云资源中心不再发起任何金额查询；只跳转 FinOps。
3. `/dashboard/cost`、`/dashboard/products`、`/cloud-resource-center/costs*` 进入弃用周期：先停止新页面调用，再添加兼容重定向/弃用标识，最后删除服务逻辑。
4. 不使用“本月总费用 / 当月天数”伪造日费用。供应商没有日粒度时必须展示“仅月账单”或“日数据不可用”。
5. 不直接跨币种求和。按原币种分组展示，若要人民币统一口径，必须保存汇率来源、汇率日期和换算金额。
6. 区分 `provisional`（未出账/估算）与 `finalized`（已出账/结算），图表和导出都显示口径。

目标数据流：

```text
云厂商账单 API
  -> Provider 账单适配器
  -> 原始不可变快照 cloud_bill_snapshots
  -> 标准账单明细 cloud_cost_line_items
  -> 日/月/年聚合查询或物化汇总
  -> FinOps 费用分析（唯一展示入口）
       -> 多云费用
       -> 账单与对账
       -> 业务分摊 / 预算 / 效率 / 优化
```

### 4.3 日、月、年费用页面

不建议创建三个结构几乎相同的路由页面。建议在 FinOps 增加“费用分析”菜单，页面顶部用“日 / 月 / 年”分段控件切换粒度，保持筛选、金额口径和下钻一致。

#### 顶部公共区域

- 期间选择器、币种、云厂商、云账号、产品、地域、业务系统、费用状态。
- 当前期间总费用、同比/环比、预算执行、未归属费用、数据完整度和最近同步时间。
- “账单金额/摊销金额”“原币/折算币”“已出账/含预估”口径开关。

#### 日统计

- 默认展示选中月份的逐日费用折线/面积图。
- 多云每日堆叠趋势，支持点击某天进入账单明细。
- 每个云显示：今日/所选日费用、本月至今、昨日环比、数据是否已出账。
- 对无真实日字段的账单显示不可用，不进行平均分摊。

#### 月统计

- 默认展示选中年份 12 个月费用及多云堆叠。
- 显示本月、上月、环比、年度累计、预算执行率。
- 每个云显示本月、上月、年度累计、占比和最近同步账期。

#### 年统计

- 展示最近 3 至 5 年年度费用、多云构成和同比。
- 每个云显示本年、上年、同比、历史累计。
- 年费用必须由真实日/月账单聚合，不能把当前月线性外推当作已发生费用；预测应使用独立系列和明显样式。

#### 多云明细矩阵

| 云厂商 | 日费用 | 月费用 | 年费用 | 币种 | 数据状态 | 最新账单日 | 操作 |
|---|---:|---:|---:|---|---|---|---|
| 阿里云 | ¥… | ¥… | ¥… | CNY | 已出账/预估 | 2026-07-22 | 查看明细 |
| 腾讯云 | ¥… | ¥… | ¥… | CNY | 已出账/预估 | 2026-07-22 | 查看明细 |
| 不支持日粒度的云 | — | ¥… | ¥… | CNY | 仅月账单 | 2026-07 | 查看说明 |

### 4.4 API 与数据模型建议

当前 FinOps 查询主要以 `billing_cycle=YYYY-MM` 为入口（`backend/app/api/finops.py:45-53`、`:192-211`）。`CloudCostLineItem` 已有 `billing_date`、`cloud_type`、`amount` 和 `currency`，具备聚合基础，但 `billing_date` 目前是字符串、金额目前是 `Float`（`backend/app/models/finops.py:133-164`），不适合作为最终财务分析模型。

建议新增统一时序接口：

```http
GET /api/finops/cost-analytics/summary
    ?start_date=2026-01-01
    &end_date=2026-12-31
    &granularity=day|month|year
    &cloud_type=aliyun&cloud_type=tencent
    &currency=CNY
    &amount_basis=payable|paid|amortized
    &include_provisional=true

GET /api/finops/cost-analytics/providers
    ?anchor_date=2026-07-22
    &currency=CNY
```

推荐响应至少包含：

```json
{
  "period": {"granularity": "month", "start": "2026-01-01", "end": "2026-12-31"},
  "amount_basis": "payable",
  "totals": [{"currency": "CNY", "amount": 0, "converted_amount": 0}],
  "trend": [{"bucket": "2026-07", "amount": 0, "status": "finalized"}],
  "by_cloud": [{
    "cloud_type": "aliyun",
    "day": {"amount": 0, "available": true},
    "month": {"amount": 0, "available": true},
    "year": {"amount": 0, "available": true},
    "currency": "CNY",
    "latest_billing_date": "2026-07-22",
    "completeness": 100
  }]
}
```

数据库演进建议：

- 将 `billing_date` 演进为 `DATE`，保留原供应商字段在 `raw_data`；历史字符串先清洗再迁移。
- 财务金额改用 `NUMERIC(20, 6)`，展示时再按币种精度舍入。
- 增加 `(billing_date, cloud_type, account_id, currency)` 组合索引。
- 增加 `charge_period_start/end`、`statement_status`、`amount_basis`、`exchange_rate_id` 或等价字段。
- 大数据量下增加按月分区或日/月聚合表；聚合结果必须可追溯到资源账单明细和原始快照。
- 缓存只缓存聚合结果，账单同步完成后按账期/云厂商精确失效。

### 4.5 当前云厂商费用能力边界

源码中阿里云、腾讯云、华为云、火山引擎、百度智能云、京东云和 UCloud 都实现了 `get_monthly_cost` 与 `get_cost_line_items`；天翼云使用基类默认的“不支持费用查询”；AWS、Azure 当前未注册 Provider（`backend/app/services/providers/__init__.py`、`backend/app/services/providers/base.py:352-369`）。

这只证明适配代码存在，不等于每个生产账号已经具备账单权限或日粒度完整性。尤其华为云适配器在缺失账单日期时会回退到账期字符串，因此日统计上线前必须按真实账号建立供应商级数据质量验收。页面必须将“不支持、无权限、未同步、部分数据、完整”区分显示，不能统一显示为 0 元。

## 5. 菜单结构审计与建议

### 5.1 当前问题

菜单由 `router.meta` 直接生成，并由递归菜单组件展示（`frontend/src/composables/useMenus.ts:19-91`、`frontend/src/layouts/DefaultLayout.vue:13-38`）。因此本次调整应改路由信息架构并保留兼容重定向，而不是在侧边栏另写一套静态菜单。

当前存在以下明确问题：

1. 一级菜单共 12 个，多个名称都使用“中心”，语义区分度不足。
2. 云资源中心有 25 个可见子项，资源类型、批量操作、任务、审计、成本和 Provider 配置处于同一层级（`frontend/src/router/index.ts:96-131`）。
3. 云资源中心“Kubernetes”与独立 Kubernetes 中心并存；前者实际只是 `resourceType: K8S` 的云资产列表，应明确命名为“K8s 集群资产”。
4. 云资源中心“云监控”使用通用 `Resources.vue`，同时又有独立监控中心，入口职责不清。
5. “资源生命周期”和“异步任务中心”都使用 `Tasks.vue`；“批量操作”仍使用 ECS 资源页，不需要独立菜单。
6. 日志中心“日志检索”和“全文搜索”都使用 `Search.vue`（`router/index.ts:490-500`）。
7. 自动化中心四种脚本和 Script 仓库都使用 `Scripts.vue`；批量执行、执行历史和执行日志复用 `Executions.vue`，形成 15 个平铺入口（`router/index.ts:511-526`）。
8. 运维中心“服务器资源”和“服务器管理”名称接近，命令审计、登录审计、会话和回放可归为“访问审计”。
9. 系统管理“角色管理”和“权限管理”可以归入“访问控制”，减少并列项。

### 5.2 一级菜单调整矩阵

| 当前名称 | 建议名称/归类 | 处理 | 理由 |
|---|---|---|---|
| 资源总览 | 运维驾驶舱 | 更名并重做内容 | 从资产统计转为跨域运营入口 |
| CMDB管理 | CMDB | 更名 | CMDB 本身已是明确领域名 |
| 云资源中心 | 云资源 | 更名、分组 | 突出多云资产与生命周期，移除“中心”泛化词 |
| 应用中心 | 应用与业务 | 更名 | 同时承载应用、环境、架构和业务归属 |
| 云成本治理 | FinOps 云成本 | 更名并成为唯一费用入口 | 兼顾行业概念与中文可理解性 |
| CI/CD中心 | 交付中心 | 更名 | 流水线、发布、审批、回滚都属于交付 |
| Kubernetes中心 | 容器平台 | 更名 | 为 K8s、Helm、Argo CD 统一平台定位 |
| 监控中心 + 日志中心 | 可观测性 | 合并导航分组，代码可保持模块独立 | 减少一级菜单并建立指标、告警、日志共同心智 |
| 自动化中心 | 自动化 | 更名并压缩子项 | 以脚本、模板、执行、调度四类组织 |
| 运维中心 | 主机运维 | 更名并按资产/访问/审计分组 | 明确 SSH/RDP/文件/会话的堡垒机领域 |
| 系统管理 | 平台管理 | 更名 | 用户、RBAC、字典和平台审计属于平台治理 |

### 5.3 推荐菜单树

```text
运维驾驶舱

CMDB
├── 资产台账
├── 业务归属与关系
├── 云账号
└── 数据质量与同步

云资源
├── 资源概览
├── 计算：云主机
├── 数据服务：RDS / Redis
├── 网络与安全：VPC / EIP / 负载均衡 / DNS / 安全组
├── 存储：对象存储 / 云盘 / 快照 / 镜像
├── K8s 集群资产
├── 资源治理：标签 / 漂移 / 拓扑
└── 任务与变更：生命周期任务 / 操作记录 / 变更历史 / 事件

应用与业务
├── 应用
├── 环境
├── 资源架构与归属
└── 应用拓扑

FinOps 云成本
├── 成本总览
├── 费用分析（日 / 月 / 年）
├── 多云费用
├── 账单与分摊
├── 业务成本
├── 预算中心
├── 资源效率
├── 优化执行
└── 治理配置

交付中心
├── 集成平台
├── 流水线
├── 发布与回滚
├── 审批
└── 交付历史与效能

容器平台
├── 集群与节点
├── 工作负载
├── 网络
├── 存储
├── 配置
├── Helm
├── Argo CD
├── Events 与资源发现
└── 访问控制与终端审计

可观测性
├── 监控：总览 / 对象 / 数据源 / Dashboard
├── 告警：活动告警 / 规则 / 通知 / SLA
└── 日志：检索 / 数据源 / 分析 / 归档 / 配置

自动化
├── 脚本库（Ansible / Shell / Python / PowerShell 用 Tab 筛选）
├── 作业模板（巡检 / 修复 / 发布用类型筛选）
├── 调度计划
├── 执行中心
└── 审批与统计

主机运维
├── 主机资产
├── 访问工作台（SSH / RDP / 文件）
├── 会话管理
├── 访问授权
└── 审计与回放

平台管理
├── 用户
├── 访问控制（角色 / 权限）
├── 数据字典
└── 平台审计
```

### 5.4 菜单迁移注意事项

- 保留旧路径至少一个版本，通过隐藏路由重定向到新路径，避免收藏、通知链接和审计记录失效。
- 不改变现有权限语义；新父分组无权限时，应由子项权限决定可见性。
- “Provider 管理”是云厂商适配器能力配置，“云账号”是租户凭据与同步范围，两者需分别命名为“云适配器”和“云账号”，避免用户误认为重复。
- “操作记录”“资源变更历史”“运营事件流”“平台操作日志”应按对象范围命名，不能都叫日志/记录。
- 资源类型页面优先使用一个路由加筛选/分组，避免每增加一种云产品就继续增长侧边栏。

## 6. Kubernetes 中心视觉审计

### 6.1 当前页面为什么显得“都是数字”

当前 Kubernetes 概览由以下三部分构成：

- Provider、Version、Status、Observed 四个文本事实（`frontend/src/views/kubernetes/KubernetesOverview.vue:24-36`）。
- Nodes、Namespaces、Pods、Clusters 四个数字入口（`:38-45`、`:81-86`）。
- Workloads、Networking、Storage、Configuration 四组文字导航（`:47-61`、`:88-106`）。

页面没有容量、资源压力、工作负载健康、异常事件、Node-Pod 关系或 Namespace 负载等空间关系。后端概览接口也只实时返回 Node、Namespace、Pod 数量（`backend/app/api/kubernetes_center.py:925-975`）。所以当前问题不能只靠加阴影、渐变或把数字做大解决；必须同时升级数据内容与视觉编码。

集群管理页则直接从筛选进入宽表，Node、Namespace、Pod 仍是独立数字列（`frontend/src/views/kubernetes/Clusters.vue:1-64`）。资源浏览器本身已经具备实时 Watch、筛选、表格、详情、YAML、Events 等高密度管理能力，不适合被 3D 替代。

### 6.2 推荐视觉方向：2.5D 集群态势场

建议 Kubernetes 概览形成一个可交互的“集群态势场”：

```text
┌ 集群上下文 / 实时状态 / 最后观测时间 / 刷新 ┐
├───────────────────────────────┬────────────┤
│ 2.5D 集群拓扑画布             │ 风险与容量  │
│ Namespace 层 / Node 平台       │ Warning事件 │
│ Workload 组 / Pod 密度与状态    │ 重启热点    │
│ Service / Ingress 关系提示      │ CPU/内存压力 │
├───────────────────────────────┴────────────┤
│ 工作负载健康 / Pod 状态 / 最近事件趋势 / 快捷下钻 │
└────────────────────────────────────────────┘
```

视觉映射建议：

| Kubernetes 对象/指标 | 视觉表达 | 交互 |
|---|---|---|
| Node | 等距平台/机架 | 点击进入节点详情和 Pod |
| Namespace | 分区或分层平面 | 点击筛选工作负载 |
| Deployment/StatefulSet/DaemonSet | 不同轮廓的工作负载簇 | 点击打开资源详情 |
| Pod | 点阵/堆叠单元，不逐个绘制大规模对象 | 状态聚合，悬停显示 Running/Pending/Failed |
| Ready/异常 | 绿色/琥珀/红色状态，不只依赖颜色并配图标/文本 | 点击进入异常筛选 |
| CPU/内存 | 平台填充率、高度或环形容量条 | 显示 request/limit/usage 口径 |
| Restart/Warning Event | 脉冲或边缘提示，禁止持续大面积闪烁 | 点击查看最近事件 |
| Service/Ingress | 轻量连接线，仅在选中时展开 | 下钻 Endpoints/Pods |

### 6.3 为什么不建议全站重型 3D

- 列表、YAML、日志和终端的首要目标是准确、高密度和低延迟，3D 会降低扫描效率。
- 大集群逐 Pod 创建 3D 对象会造成 GPU、内存和交互负担，也会产生视觉噪声。
- WebGL 需要处理低性能终端、远程桌面、浏览器兼容、失焦暂停、显存回收和无障碍降级。
- 旋转地球、发光数字和无业务映射的粒子效果只增加装饰，不提升故障定位能力。

因此推荐：概览/拓扑使用 2.5D，资源列表和详情继续使用 2D；超过阈值时 Pod 按工作负载或 Namespace 聚合，不画全量实体。

### 6.4 技术路线

当前项目已有 `echarts@6.1.0`，但没有 `three` 或 `echarts-gl`（`frontend/package.json`）。建议分两级实施：

1. 首选方案：SVG/Canvas + CSS 等距变换，或使用现有 ECharts graph/custom series，先完成 2.5D 视觉和真实下钻，不增加重型依赖。
2. 可选增强：独立原型验证后再引入 Three.js，并按路由懒加载；ECharts GL 与当前 ECharts 6 的兼容性必须先单独验证，不能直接加入生产包。

无论采用哪种技术，都必须具备：

- 2D 降级视图和“减少动态效果”支持。
- 画布懒加载、不可见时暂停动画、组件卸载时释放资源。
- 默认静态相机，不自动旋转；仅允许有限缩放和平移。
- 1,000、5,000、10,000 Pod 规模的聚合和帧率测试。
- 颜色之外的状态符号、键盘可达的替代列表、可读 Tooltip。
- 视觉区域失败时不影响集群选择、列表跳转和资源管理。

### 6.5 概览 API 需要补充的数据

建议将概览 API 从“资源计数”扩展为“态势快照”，至少增加：

- `node_summary`：总数、Ready、NotReady、CPU/内存 Capacity、Allocatable、Requests、Limits、Usage。
- `pod_summary`：Running、Pending、Failed、Unknown、重启总量、重启 Top。
- `workload_summary`：Deployment/StatefulSet/DaemonSet/Job 的 desired、ready、unavailable。
- `namespace_summary`：Pod、工作负载、Warning Events、requests/usage 聚合。
- `network_summary`：Service、Ingress、EndpointSlice 和无后端服务数量。
- `storage_summary`：PV/PVC、Pending PVC、容量和 StorageClass。
- `event_summary`：最近 1 小时/24 小时 Warning 数和 Top Reason。
- `metrics_status`：Metrics API/Prometheus 的数据源、观测时间和降级原因。

这些数据可并发调用 Kubernetes API、Metrics API 和已接入的 Prometheus，但必须设置总超时、分项降级和短 TTL（建议 10 至 30 秒）。一个分项失败不能让整个概览变成空白；响应中应逐项标记 `available/source/observed_at/error`。

## 7. 分阶段实施建议

### 阶段 A：职责和路由收口（P0）

- 确认四个领域的页面责任矩阵。
- 从 Dashboard 和云资源概览移除费用及重复资产分布。
- Dashboard 改为运维驾驶舱；云资源概览补充漂移、标签覆盖和任务信号。
- 隐藏云资源旧成本菜单，旧路径重定向到 FinOps。
- 完成菜单更名、分组和旧路径兼容。

完成标准：用户不会在首页、CMDB、云资源和 FinOps 看到相同的一组资源图表；全站金额只有 FinOps 展示。

### 阶段 B：费用分析统一能力（P0）

- 建立费用指标口径、日期、币种、预估/结算状态标准。
- 增加日/月/年统一聚合 API 和 Provider 完整度矩阵。
- 建设 FinOps“费用分析”页面及多云日/月/年矩阵。
- 对七个现有账单适配器逐云验证日粒度、月汇总、年度累计和对账。
- 将旧成本接口进入正式弃用流程。

完成标准：同币种、同口径下，日汇总之和等于月汇总，月汇总之和等于年汇总，并能下钻到原始账单明细；不支持日粒度时显示不可用而非 0。

### 阶段 C：Kubernetes 2D/2.5D 视觉升级（P1）

- 扩展概览态势 API，先完成真实健康和容量数据。
- 重做概览信息层级、集群态势场、风险侧栏和趋势区。
- 升级集群管理页：状态摘要、容量条、健康度和最近异常替代纯数字列堆叠。
- 保持资源浏览器的表格/详情交互不变，仅统一层级、空态和状态视觉。

完成标准：用户无需进入资源列表即可定位异常集群、压力节点、异常工作负载和 Warning Event，并可一跳下钻到真实筛选结果。

### 阶段 D：可选 WebGL 原型（P2）

- 用真实大集群数据验证 Three.js 或 ECharts GL 原型。
- 达到性能、可访问性和降级标准后才合入生产；否则保留 2.5D Canvas/SVG 方案。

## 8. 验收清单

### 信息架构

- Dashboard 源码和网络请求中不再出现费用、资源类型、云厂商和地域资产统计。
- 云资源概览中不再出现任何金额，仍能完成资产结构和治理下钻。
- CMDB、云资源相同资产的入口有明确不同任务，不出现两个同构资源列表。

### 成本

- 全站所有金额入口位于 `/finops/*`。
- 日、月、年查询支持云厂商/账号/产品/业务筛选和 CSV 导出。
- 多币种不直接相加；折算金额可追溯汇率。
- 日/月/年聚合可追溯到账单明细和快照。
- 不支持、无权限、未同步、部分完成、完整五类状态可区分。
- 旧成本 API 有明确弃用日期、调用监控和兼容策略。

### 菜单

- 一级菜单命名不再普遍使用“中心”。
- 云资源、自动化、可观测性和容器平台按任务域分组，避免超长平铺。
- 同一 Vue 页面不再以多个近义菜单重复暴露；类型差异使用 Tab/筛选。
- 旧收藏链接、通知链接和 RBAC 菜单可见性通过回归测试。

### Kubernetes 视觉

- 概览显示健康、容量、异常和关系，而不是仅显示数量。
- 2.5D 对象均能下钻到实时资源列表或详情。
- 大规模集群采用聚合，不逐 Pod 绘制。
- 低性能/无 WebGL/Reduced Motion 环境自动降级到 2D。
- 视觉组件异常不影响 Kubernetes 的列表、YAML、日志、Exec 和变更操作。

## 9. 最终建议

建议立即批准阶段 A 与阶段 B 的产品/技术设计，二者直接解决当前重复感和费用口径风险；Kubernetes 先实施阶段 C 的真实态势数据与 2.5D 总览，不应把“引入 3D 库”当作视觉升级的起点。

本轮没有修改任何业务代码。后续进入开发前，需先确认以下三项决策：

1. 首页正式更名为“运维驾驶舱”，且不再承载任何资产分布和金额。
2. FinOps 的 `CloudCostLineItem + CloudBillSnapshot` 成为唯一费用事实链路，旧成本接口进入弃用。
3. Kubernetes 采用“概览 2.5D、管理页 2D”的产品原则，真正 WebGL 仅作为通过性能验收后的可选增强。
