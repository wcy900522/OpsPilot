# 30 项审计问题及验收索引

表现与目标摘自原清单，已核对所引源码存在；不代表每条已重新浏览器复现。P1/P2/P3 按原清单而非路线图分组。API 为 src/api 下模块。凡涉业务数据均依赖相应只读角色与真实样本；纯 UI 依赖可达前端。风险以原始等级排列。详见 API-Dependency-Map 与任务台账。

| 编号/风险 | TASK | 路由 | 源码 | API | 原始表现 | 目标 | 复验 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| I01 · P1 | 03 | 平台运营总览 `/dashboard` | src/views/Dashboard.vue | dashboard | 失败执行卡汇总云操作、自动化、发布，点击只到失败云操作 | 保留总数，点击给三域分解及同一 24h 过滤链接 | 按三来源核对24h |
| I02 · P1 | 03 | 平台运营总览 `/dashboard` | src/views/Dashboard.vue | dashboard | 回滚计数进入通用历史兼容入口，治理计数进入泛治理页 | 支持过滤的对象直达；无对应过滤时给出计数明细入口 | 回滚/治理各查真实对象 |
| I03 · P1 | 04 | 多云概览 / 全部资源 `/cloud-resource-center/overview`、`/cloud-resource-center/resources` | src/router/index.ts, src/layouts/DefaultLayout.vue | resources | 全量库存有可用路由却不在菜单，菜单搜索只遍历可见叶子 | 提升统一库存入口，类型链接继续作为预筛选 | 只读角色菜单、直达、返回 |
| I04 · P1 | 05 | CMDB 资产 `/cmdb/assets` | src/views/cmdb/Assets.vue, src/router/index.ts | resources/applications | 详情只有基础、网络、标签、原始数据。当前 CMDB 菜单缺乏类型定义、关系、数据质量和生命周期工作区 | 以资产身份为中心串联已有归属、漂移和同步事实；确认模型和权限后再增 CI 能力 | 已绑定/未绑定/过期 CI |
| I05 · P1 | 04 | 云实例 `/cloud-resource-center/ecs`、`/cloud-resource-center/rds` | src/views/cloud-resource-center/Resources.vue | cloudResourceCenter | 详情为八项基础/网络字段加折叠 JSON，缺少显式应用归属、成本、变更、生命周期区 | 首屏呈现状态、规格、网络/归属摘要，详情分区后链接现有应用、成本和变更页面 | 跨账号同名对象 |
| I06 · P1 | 07 | 费用分析→账单 `/finops/cost-analysis` → `/finops/billing` | src/views/finops/CostAnalysis.vue, src/views/finops/Billing.vue | finops | 账单明细按钮只推路径；账单使用内部默认账期，云别与金额上下文未传递 | 同步账期、币种、厂商、可支持的金额口径，不能等价转换时提示差异 | 非默认账期与币种 |
| I07 · P1 | 07 | 成本总览 `/finops/overview` | src/views/finops/Overview.vue | finops | 无摘要时优化进度条使用 0，责任逾期等部分字段回退 0，预算卡元信息显示 0 项 | 摘要错误保留已知事实并标记过期，其余未知用“—”和重试，不渲染可信的 0 条或 0% | 失败对照真实零 |
| I08 · P1 | 01 | 公开登录 `/login` | src/views/Login.vue | auth | 用户名、密码依赖占位提示；填入后标签消失。空提交后焦点保持按钮，输入实测缺少错误关联 | 加持久中性标签、关联行内错误，聚焦首个失败字段，保留自动填充 | 空提交与键盘焦点 |
| I09 · P1 | 13 | 全站外壳 / 菜单检索 | src/layouts/DefaultLayout.vue, src/layouts/DefaultLayout.vue | 无 | 小于等于 980px 默认图标侧栏，展开仍使用侧栏宽度，面包屑隐藏，搜索入口最窄 32px | 窄屏改覆盖式带标签导航，关闭回焦，保留模块定位和较大命中区 | 375px 菜单关闭回焦 |
| I10 · P1 | 07 | 成本账单 `/finops/billing` | src/views/finops/Billing.vue | finops | 一个账期操作并行触发账单、对账、分摊、单位成本、比较和任务六路，明细请求 limit 1000 | 优先加载账单及对账摘要，历史和比较按可见区/Tab 请求，明细服务端分页 | 大账单及次级 tab 请求 |
| I11 · P1 | 02 | 多云 / CMDB / K8s 对象列表 | src/views/cmdb/Assets.vue, src/views/cloud-resource-center/Resources.vue | resources/kubernetes | 多列最小宽度与固定右操作叠加，字段折叠和首列粘滞未系统化 | 资产身份、状态、时间置前，次要字段放列配置或展开，移动提供摘要和详情 | 长 ID 与局部滚动 |
| I12 · P2 | 04 | 多云资源 `/cloud-resource-center/resources`、CMDB `/cmdb/assets` | src/views/cloud-resource-center/Resources.vue, src/views/cmdb/Assets.vue | resources | 同一资源的云厂商、区域/可用区和类型有原始码与中文词并存。CMDB 双行身份，多云分列 | 共用资源标识、中文名称＋兼容代码与覆盖口径；高级字段按类型显示 | 跨厂商状态对照 |
| I13 · P2 | 04 | 产品目录、类型目录 `/cloud-resource-center/product-catalog`、`/cloud-resource-center/ecs` | src/views/cloud-resource-center/ProductCatalog.vue, src/views/cloud-resource-center/Resources.vue | cloudResourceCenter | 正式产品目录与抽屉入口“资源类型目录”术语近似。产品页已有目录口径说明 | 标为「厂商产品目录」「平台资源类型」和「已同步实例」，明确单位、状态和查询边界 | 目录/库存口径对照 |
| I14 · P2 | 08 | 容器平台态势 `/kubernetes/overview` | src/components/kubernetes/ClusterSpace.vue | kubernetes | 资源轨道为固定分类节点和逻辑示意，Pod 点阵上限 24 | 保留已有导航语义，提升图例；用按 namespace 展开的真实关系提供诊断入口 | 轨道与对象关联对照 |
| I15 · P2 | 08 | Pod 工作台 `/kubernetes/workloads/pods` | src/views/kubernetes/KubernetesResourceExplorer.vue | kubernetes | Conditions、Events、Logs、Related 分 Tab，日志权限另受控 | 将关键原因、重启数、最近事件和日志可用性汇聚在首屏并连接已有面板 | 异常 Pod、事件、拒绝日志 |
| I16 · P2 | 09 | 发布、流水线 `/cicd/releases`、`/cicd/pipelines` | src/components/cicd/ReleaseDetailDrawer.vue, src/views/cicd/Pipelines.vue | cicd | 发布抽屉有步骤和审计，构建日志在流水线层独立弹窗，主要是可换行 pre | 在确有映射的步骤提供构建日志链接，加入查找、跳失败行和匹配高亮 | 失败步骤与真实构建 ID |
| I17 · P2 | 10 | 监控总览 `/monitoring/overview` | src/views/monitoring/Overview.vue | monitoring | 同一柱状图并列资源、应用、集群、Targets、告警数量，口径不同 | 将接入覆盖做可点击行，将趋势用于同口径告警状态和时间序列 | 覆盖计数与趋势单位 |
| I18 · P2 | 05/06 | 应用列表、资源架构、云拓扑 `/applications`、`/applications/architecture`、`/cloud-resource-center/topology` | src/views/applications/ApplicationList.vue, src/views/cloud-resource-center/Topology.vue | applications | 应用到资源的入口已存在，资源详情下缺少反向到应用的路径，拓扑命名重叠 | 共享对象标识与选中状态，明确三种任务输出，给资源详情补反向跳转 | 双向绑定及缺失 |
| I19 · P2 | 14 | 全站 ECharts 与 FinOps 排行 | src/components/BaseChart.vue, src/views/finops/CostAnalysis.vue | finops | 共享容器提供图表名、状态及 hover tooltip，未提供统一键盘数值查询、表格摘要和重试模式 | 定义每类图的单位、短图例、可点按详情、结构化值表及降级反馈 | 小屏图表单位及读数 |
| I20 · P2 | 01 | 部分深色页面及跨模块组件 | src/styles/tokens.css, src/components/common/StatusTag.vue, src/views/cloud-resource-center/Overview.vue | 无 | 现有 Tokens 与内联色值同时生效。共享状态组件与各页面风险/厂商/资源标签分别映射 | 共享语义状态映射，单列厂商和数据分类色，逐页迁移硬编码 | 暗色状态、对比与减弱动效 |
| I21 · P2 | 13 | 登录 `/login` | src/views/Login.vue | auth | 移动端隐藏品牌区，只剩 Secure Access 和通用登录标题。桌面与手机都预填 admin 并无常驻字段标签 | 在表单保留小型 ICH 标志与正式名称，账号默认留空并支持浏览器填写 | 手机品牌及空账号 |
| I22 · P2 | 12 | 首页与嵌套路由 | src/router/index.ts, src/layouts/DefaultLayout.vue | 无 | 导航拒绝后跳驾驶舱，旧深链与隐藏页的可见定位可能不完整 | 保留清晰目标、返回路径和资格说明，继续由 API 拒绝未获授权请求 | 受限角色直链与返回 |
| I23 · P2 | 16 | 登录 / 全站首屏 | src/main.js, src/components/BaseChart.vue | 无 | 登录静态视图依赖整库 Element Plus、全局图标、四个字重。业务图表包装引入整个 ECharts | 分清初始与路由资产，再按实际包与长任务证据拆分，维持既有 Vue 技术栈 | 同机同数据生产包前后对照 |
| I24 · P1 | 02/10 | 监控警报 `/monitoring/alerts`、主机与容器监控 | src/views/monitoring/Alerts.vue, src/views/monitoring/Objects.vue | monitoring | 告警列表可筛选并批量确认/恢复/关闭，但表格缺少单条详情和关联资源入口 | 优先展示可确认的资源/应用关系，缺失时给精确搜索或解释，不猜测映射 | 告警来源与确定性对象 |
| I25 · P3 | 15 | 登录、FinOps、K8s 页头 | src/views/finops/Overview.vue, src/components/kubernetes/ClusterSpace.vue | 无 | 登录的装饰标题、FinOps kicker、轨道英文状态并存，中文运维界面层级不一致 | 中文主标题与状态时间先行，保留实际提供诊断线索的标记 | 品牌文案不覆盖诊断信息 |
| I26 · P3 | 15 | 长期值守的深色主题 `/dashboard` 等 | src/styles/index.css, src/composables/useUiPreferences.ts | 无 | 深浅对比可建立层级，光流、阴影和渐变在多个面板竞争 | 默认值班显示静态分隔、简明风险色；演示沿用已有动效偏好，减少持续循环 | 工作/演示/reduce |
| I27 · P3 | 04 | 云账号、域名与目录 | src/constants/index.js, src/views/cloud-resource-center/Providers.vue | cloudResourceCenter | 厂商使用文本、标签与分类色；官方 Logo 授权、各服务图形和暗色底适配缺乏本轮逐厂商比对 | 先统一名称和标识尺寸，再核对正式 Logo 来源，文字作为兜底 | 多厂商文字回退与标识 |
| I28 · P2 | 11 | 日志/自动化/主机/系统多入口 | src/router/index.ts, src/components/common/RecordDrawer.vue | logCenter/automation | 统一审计、专业会话审计、系统日志以及自动化执行记录并列；不同工作台的记录详情、过滤和反馈各有实现 | 用来源、对象 ID、时间范围链接相互回查，各详情继续显示领域字段 | 跨来源记录与原始证据 |
| I29 · P2 | 13 | 登录页 `/login` | src/views/Login.vue | auth | 手机登录按钮 40px，高度较低。横屏时纵向摆放与提示可见性见实测 | 触屏目标按 44px 验收，支持键盘弹出时保持焦点和提交可滚动可见 | 横屏及44px触达 |
| I30 · P1 | 03 | 活动告警和同步失败 `/dashboard` → `/monitoring/alerts`、`/cmdb/sync-tasks` | src/views/Dashboard.vue, src/views/monitoring/Alerts.vue, src/views/cmdb/SyncTasks.vue | monitoring/syncTasks | 活动告警带 `status=firing,active`，同步失败带 `status=failed`，目标页分别初始化控件为空、仅从 URL 读取云账号 | 一致定义状态枚举、单选/多值与时间窗，点卡后的第一次请求和界面状态须可解释 | 比较 URL、首次请求、窗口与数量 |
