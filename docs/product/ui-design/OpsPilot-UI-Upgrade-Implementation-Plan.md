# OpsPilot 双主题升级实施计划

2026-12-15 · 当前阶段止于审计与设计。下列步骤为确认后的开发建议，尚未实施。

## 范围及依赖

覆盖身份入口、工作台外壳、公共控件、可视化、专用画布和 [135 条正式页面路由](evidence/routes.csv)。同时检查旧链接及隐藏页面。工作区新增文档复核入口按最终选取版本补入。复用 Vue、Pinia、Element Plus、ECharts 与现有工具链。保留所有业务查询、数据模型、权限、接口、数据库、操作语义和路由标识。无新增依赖计划。

开发前确认默认深色、浅色深导航、按浏览器保存的偏好，以及 [Token 规范](OpsPilot-Design-Token-Specification.md)中的对比度补充色。登录后取证需要现有的获准只读访问。对只读角色不可见的运维场景，使用获准的隔离验证环境与真实可审阅数据。不得为取证在正式站创建角色、改变权限或发起真实运维操作。

## 实施顺序

文件路径默认相对 `frontend/src/`。按责任区列出优先复核和修改文件，路由 CSV 补全每个业务视图文件。仅在确认实际命中后修改具体页面。

|批次|前置依赖|工作与文件清单|退出条件|
|---|---|---|---|
|0 基线|用户确认进入开发，具备对应访问条件|核对 `frontend/index.html`、`frontend/package.json`、`router/index.ts`、`composables/useMenus.ts`、`usePermission.ts`、`stores/auth.js` 与正式版本。导出路由、主题、角色、视口、关键操作基线|R01、R08 有可追踪结果，明确哪些状态仍需授权。现有改动隔离，回退包可用|
|1 主题基础|0 的基线与色板确认|`frontend/index.html`、`main.js`、`App.vue`、`composables/useUiPreferences.ts`、`styles/tokens.css`、`styles/index.css`、`styles/semantic-colors.css`、`styles/knowledge.css`。实现根主题、偏好、语义色和旧变量兼容|U01、U02 通过首绘、异常回落、对比度单测。先在验证环境开放切换|
|2 外壳和身份|1|`layouts/DefaultLayout.vue`、`components/MenuItemRenderer.vue`、`views/Login.vue`、`views/ChangePassword.vue`、`components/login/LoginBackdrop.vue`。拟增加 `components/common/ThemeControl.vue` 共用选择器|U08、R02 的导航与身份部分通过。两主题首屏、折叠、搜索及键盘可用，菜单与角色一致|
|3 公共组件|1、2|`styles/workbench-pages.css`、`styles/list-pages.css`、`components/common/` 下的 `PageHeader.vue`、`MetricRail.vue`、`ListWorkbench.vue`、`ListFilterBar.vue`、`ListPagination.vue`、`DataTableCard.vue`、`listColumns.js`、`StatusTag.vue`、`ListEmptyState.vue`、`QueryFeedback.vue`、`RecordDrawer.vue`、`TableActions.vue`|U06、U09、R02–R04 各有组件验证。以资产列表、权限弹窗、应用抽屉为样本，检查空态和复杂表单|
|4 可视化|1、3|`components/BaseChart.vue`、`utils/chart-policy.ts`、`components/charts/`、`components/dashboard/ResourceTopology.vue`、`components/finops/Cost*Chart.vue`、`components/cicd/ReleaseStatisticsCharts.vue`、`components/applications/AppTopologyScene.vue`、`topologyScene.js`。核对 ChinaMap 使用情况|U04、U10 的图表项通过，切换后选中、缩放、图例和时间窗保留，不重复加载或泄漏实例|
|5 业务适配|2–4|按下表逐组复验，先资源列表和阅读页，再处理驾驶舱、图表和专用工作区|所有模块有覆盖记录，解决 U03、U05、U07、R03–R07，未测项单列|
|6 验收与交付|5 与真实业务证据|`frontend/playwright.config.ts`、`frontend/tests/e2e/`，核查既有 `information-architecture.spec.ts`、`kubernetes-center.spec.ts`，拟增加 `dual-theme.spec.ts` 和 `layout-regression.spec.ts`|达到[验收标准](OpsPilot-UI-Acceptance-Criteria.md)，核对产物、备份和恢复演练结果后再按发布流程执行|

## 业务适配清单

|批组|对应 `views/` 目录与重点文件|依赖和测试重点|
|---|---|---|
|5A 资源|`cmdb/{Assets,Accounts,Resources,SyncTasks}.vue`、`cloud-resource-center/{Resources,ProductCatalog,Domains,Topology,Overview}.vue`、`applications/{ApplicationList,Architecture,Topology}.vue`|公共列表、详情和图表。多云 14 个资源变体逐项核对字段、筛选和行操作。专有目录及 DNS 抽屉同步检查|
|5B 云原生和知识|`kubernetes/{KubernetesResourceExplorer,KubernetesOverview,Clusters}.vue`、`knowledge/{KnowledgeHome,KnowledgeDocument,KnowledgeDocuments}.vue`、`components/knowledge/KnowledgeEditor.vue`|核对 20 个集群资源变体、事件、关联表和专用标签。检查阅读、编辑、版本、治理与长文滚动|
|5C 驾驶舱与成本|`Dashboard.vue`、`monitoring/{Overview,Objects,Targets,Alerts,Certificates}.vue`、`finops/{Overview,CostAnalysis,Billing,Governance,Optimization}.vue`、`components/finops/FinOpsPageHeader.vue`|重点测告警、金额与时间，检查总览、分摊和治理之间的可追溯性。保持成本事实与预测的区别|
|5D 交付与查询|`cicd/{Pipelines,Releases,Approvals,Rollback}.vue`、`automation/{Overview,Jobs,Executions,Approvals}.vue`、`log-center/{Search,Sources,Audit}.vue`|覆盖历史跳转、状态、检索前后、审批与风险文案。不得触发正式发布、执行、审批或回滚|
|5E 运维与管理|`operations/{ServerResources,FileManager,SshTerminal,RdpDesktop,SessionReplay,PermissionGrant}.vue`、`system/{Users,Roles,Permissions,Dictionaries,AuditLogs}.vue`|核验专用内容区、受限入口、授权视图和审计阅读。远程会话仅在获准的验证环境中测试|

## 风险与测试方案

|风险|影响与概率预估|验证和缓解|
|---|---|---|
|全局变量穿透局部组件和浮层|高 / 高|按表面验证前景、边界和焦点。截取弹层展开态，在每批检查固定列、菜单与弹窗|
|图表或编辑器只在初次挂载读主题|高 / 高|切换前后比较像素、编辑选区、图例及业务请求数。按需更新实例，避免重挂根组件|
|导航折叠与共享视图布局回归|高 / 中|测容器宽度和断点两侧，保持页级横滚为零，遍历共享组件的各个资源类型|
|权限显隐、未保存内容或远程连接受影响|高 / 中|记录操作可见性、路由、表单状态。只读验证，隔离环境检查换肤副作用。出现异常暂停该批|
|合入未发布的业务改动|高 / 中|核对生产入口与源码对应关系，按批次审核变更清单，保留既有工作区文件及旧静态资源|
|运行资源压力、首屏闪烁与样式体积增长|中 / 中|同一设备对照首屏和路由耗时，记录构建产物和主包变化。按仓库要求串行执行，压力门槛未满足时暂停重任务|

验证层次依次为变量取值及对比度、组件状态、路由与角色、真实数据下的布局和交互、浏览器兼容与性能、发布后只读检查。核查现有测试是否拦截业务请求，存量模拟用例不能作为真实页面证据。项目构建和测试遵循 `AGENTS.md`，通过 `bash /work/my_cmdb/ops-diagnostics/run-guarded.sh` 运行，完整构建加 `--build`。本阶段未进行构建和发布。

## 发布与回滚方案

1. 发布前记录当前正式版本、静态文件指纹、健康状态和可恢复的完整前端目录。使用通过验收的同一产物，先传带哈希的静态资源，逐项验证，再原子切换入口，保留旧资源供存量会话使用。
2. 切换后验证入口与资源指纹、API 就绪、登录页、受保护路由、两个主题、导航和核心业务只读流程。若出现白屏、权限不一致、关键内容不可读、编辑数据丢失、非预期业务请求或资源加载失败，停止后续发布并恢复前一已验证入口。
3. 回退前确认线上入口仍属于本次发布。若已有新版本覆盖，先核对版本归属。恢复备份入口及所需旧资源，复查哈希、健康、两类角色和核心页面。旧版应能忽略新增主题偏好，禁止清空会话或其他设置。
4. 源码按本批独立变更反向恢复，保留无关修改与问题证据。数据库与后端均无迁移。将失败路由、版本、现象和复验结果回填问题清单。
