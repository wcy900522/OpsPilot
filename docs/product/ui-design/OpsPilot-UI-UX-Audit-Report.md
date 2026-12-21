# OpsPilot 全站 UI/UX 审计报告

2026-12-15 · 第一阶段 · 设计评审稿

**建议沿用现有 Vue 工作台，在根节点建立双主题。** 当前投资回报最高的三项是把表面色与文字色按使用场景配对，统一列表与详情的空间分配，以及让图表和浮层跟随主题更新。现有路由、权限、查询状态、导航折叠和阅读页网格均可复用。登录后的视觉取证尚有缺口，当前结论不足以签署全站视觉验收。

## 证据边界

正式入口 `frontend/dist/index.html` 与 `output/releases/refinement-20261215/dist/index.html` 的 SHA-256 均为 `ff7cf0803aa8a32081e452933dd4e4104bf362d43efbb878934041ab3b5343ff`。下文源码路径相对于该版本 `frontend/src/`。本阶段只生成文档与审计证据，没有构建、部署、更改数据或模拟接口。

工作区与正式版有差异。`frontend/src/router/index.ts` 多出 `/knowledge/documents/:id/review`，并将全部云资源入口改为可见。工作区另有未发布的颜色与布局草稿，背景 `#19212C`，已排除在正式基线外。实施前应按实际待合入版本重新导出路由。

|证据等级|方法与范围|可支持的结论|
|---|---|---|
|A 正式访问|Chromium 149，经本机 Nginx 正式虚拟主机访问 [20 个地址](evidence/browser.json)，逐个核对入口哈希|登录页、导航守卫结果、截图、计算样式和尺寸。无已授权登录上下文，19 个地址均落到保留原地址的登录页|
|B 布局测量|[阅读页测量](evidence/reader-css.json)，离线载入同版三份编译 CSS，按原类名和作用域属性搭建空结构，改变视口与折叠类|仅代表 CSS 几何行为。没有挂载业务组件、注入数据或检验实际点击、滚动与加载|
|C 源码分析|[完整路由清单](evidence/routes.csv)，解析路由 AST，扫描所有组件入口及 211 份源文件，并对高复用和专用视图重点复核|证明实现与风险位置。条件分支、实际数据密度及权限差异仍需浏览器复查|
|D 设计计算|[目标色板配对](OpsPilot-Design-Token-Specification.md)，按相对亮度计算|仅说明给定纯色组合。透明叠加、图表像素和交互态需另测|

## 浏览器结果

20 个请求均返回正式应用入口，未观察到控制台错误、页面异常或 HTTP 4xx/5xx。登录页在以下六个视口的文档横向及纵向溢出均为 0。截图以 PNG 保留，分析依据为 DOM、计算样式及几何数据，本轮未逐图人工目检。截图没有展示已登录业务数据。

|截图|登录表单区宽 × 高|观察|
|---|---|---|
|[1280 × 800](evidence/login-1280.png) · [1366 × 768](evidence/login-1366.png)|441 × 558|双栏外框固定 960 × 560，低高度需再测 OTP 和校验提示|
|[1440 × 900](evidence/login-1440.png) · [1920 × 1080](evidence/login-1920.png)|441 × 558|标题 28px，副标题 13px，提示 12px，输入框高 42px，按钮高 40px|
|[390 × 844](evidence/login-390.png) · [320 × 640](evidence/login-320.png)|356 × 388 和 286 × 388|窄屏表单占满可用宽度，软键盘未测|
|[首次 Tab](evidence/login-tab.png) · [资产入口受限](evidence/guard-cmdb.png)|441 × 558|保留键盘操作后及跳转后画面。各受限入口共用登录界面，逐项落点见 JSON|

当前登录按钮字色 `#071B30` 对 `#65B6FF` 为 8.02∶1。`Login.vue` 的用户名与密码输入使用占位提示，缺少持续可见标签，OTP 有显式无障碍名称。`ChangePassword.vue` 已有顶置标签。登录品牌和导航使用 InfraControlHub / ICH，项目称 OpsPilot，品牌命名保留现状待产品确认。

## 架构与样式

|层面|审计发现与影响|
|---|---|
|技术栈|`package.json` 与 `main.js` 使用 Vue 3、Vite 6、Vue Router 4、Pinia、Element Plus 2、ECharts 6、Axios、自托管 Inter，JS/TS 并存，SFC 使用 CSS 与 Less。路由按需加载，登录独立于工作台|
|全局布局|`router/index.ts` 挂载 `DefaultLayout.vue`。同目录 `MainLayout.vue` 未作为当前路由外壳。侧栏与主区为相邻 flex 项，主区 `min-width:0`，顶部与 `.content` 分离，页面根负责留白。折叠宽度与阅读页测量见[布局规范](OpsPilot-Global-Layout-Specification.md)|
|主题链路|`main.js` 加载 Element Plus、路由和 `styles/index.css`。入口引入 tokens、workbench-pages、list-pages、semantic-colors 四份样式。路由另引入 `knowledge.css`。`useUiPreferences.ts` 仅管理动效、系统减弱偏好及页签可见性。根 `color-scheme` 固定 dark，知识库局部 light 覆盖不覆盖挂在 body 的浮层|
|表面与控件|正式页底、导航、卡片依次为 `#0E1013`、`#14161A`、`#1B1E23`。`semantic-colors.css` 多类实心操作共享 `--color-on-primary`，浅色按钮的前景与 hover 需要分别验算。表格已统一固定列与条纹行填色|
|复用与密度|68 处 `<PageHeader`、15 处 `<ListWorkbench`、135 处 `<el-table`、83 处 `<el-dialog`、21 处 `<el-drawer`。既有通用组件也有局部重复实现。`index.css` 定义 48/40px 两档行高，未找到设置密度的运行时代码|
|图表|`BaseChart.vue` 具备 ResizeObserver、空态、卸载清理、图例和缩放记忆。`chart-policy.ts` 在预处理时读取根变量，监听动效。CSS 改色无法保证 Canvas 和缓存的 option 同步更新。共 18 处 `<BaseChart`，直接初始化在 BaseChart 和 ChinaMap，未找到 ChinaMap 当前调用点|
|权限与会话|`router/index.ts`、`usePermission.ts`、`useMenus.ts` 与 `DefaultLayout.vue` 共同决定可见项和跳转。未登录、强制改密、无权限返回驾驶舱、菜单搜索、不可用告警入口均应纳入回归。没有操作正式账号|
|响应式|112 处 `@media` 散布于 66 个文件。7 处 `@container` 位于阅读、知识首页和列表样式。导航可伸缩时，固定视口断点不能完整反映图表、指标和筛选器的可用宽度|

扫描范围为 160 个 Vue、33 个 JS、12 个 TS、6 个 CSS 文件。十六进制颜色样式候选 218 次分布于 37 个文件，`rgb()` 与 `rgba()` 共 211 次分布于 33 个文件，`!important` 39 次，`linear-gradient` 45 次。统计含 token、注释及可能未引用的组件，不能直接当成违规数。优先复核 `knowledge.css` 的 22 处十六进制值、`LoginBackdrop.vue` 的 16 处、云资源概览的 14 处及 FinOps 页头的 21 处 RGB 函数。视图中完全相同的 `.page-head` 布局声明出现 8 次，`.page-head p` 声明出现 9 次。清理前先确认模板是否仍使用这些类。

## 全站模块矩阵

共 181 条路由记录。按有子级优先分类，17 条为分组或外壳，29 条为纯跳转，135 条为页面，包含 17 条自身标记隐藏的页面。对应 91 个不同页面文件。下表访问列为正式浏览器路径，除登录外均受登录限制。右栏是源码判断和复验重点。完整子路由、源文件、行号、隐藏属性和组件关键词可在 CSV 筛选，关键词仅作定位。

|模块|页面 / 文件|访问入口|审计重点|
|---|---:|---|---|
|身份|2 / 2|`/login`、`/change-password`|登录背景多层纹理、半透明外框与改密独立面板需统一。校验、验证码、失效态待核|
|驾驶舱|1 / 1|`/dashboard`|`Dashboard.vue` 按 1650px 切换八列与四列指标。SVG `ResourceTopology` 有键盘节点和 570px 最小宽，需保留局部滚动与状态说明|
|资产管理|4 / 4|`/cmdb/assets`|类型 KPI、高级筛选和多行标识占用首屏，表格最大高 620px。隐藏的 `Resources.vue` 194 行明确标识拓扑规划中，不能把占位关系视为已接入数据|
|多云资源|24 / 11|`/cloud-resource-center/overview`、`/cloud-resource-center/topology`|14 条路由复用 `Resources.vue`。拓扑高 620px，节点、边、标签硬编码，浅色背景下标签 `#E2E8F0` 风险突出|
|应用与业务|5 / 5|`/applications`、`/applications/topology`|应用、环境、业务系统与架构绑定共用标识。二维画布最小宽 760px，另有 `AppTopologyScene` 和全屏模式，需核换肤后的选中、缩放和详情|
|云成本治理|7 / 7|`/finops/overview`|成本总览五列指标、专用页头、分摊表、治理表单。保留金额精度、币种、统计周期、数据完整性及优化闭环|
|持续交付|6 / 6|`/cicd/pipelines`|三类下拉、双行标识、发布详情、审批与回滚。需区分状态与可执行动作，保留操作许可|
|Kubernetes|27 / 8|`/kubernetes/overview`、`/kubernetes/workloads/pods`|20 条路由共用资源浏览器。`KubernetesResourceExplorer.vue` 263 行以关联资源分组表呈现关系，应用拓扑亦含集群资源。未检出独立集群拓扑路由。YAML、事件、日志与终端需分层处理|
|监控告警|14 / 10|`/monitoring/overview`|对象和目标各复用三条路由。工作台 gap 与局部 margin 重叠，图表和数据源表均高 310px。告警、通知与证书有效期需强化语义|
|日志中心|6 / 6|`/log-center/overview`|`Search.vue` 含数据源、表达式、关键字、级别。长消息与检索条件争抢宽度，等待检索与无匹配应分开|
|自动化|7 / 7|`/automation/overview`|近期样本图 290px，最近记录表上限 330px。保留样本口径，区分审批中、取消、失败，旧链接仍有跳转入口|
|主机运维|13 / 13|`/operations/resources`|`ServerResources.vue` 表单分目标、认证、连接选项。文件管理、终端、远程桌面、回放属专用工作区，未发起连接或执行操作|
|知识库|14 / 6|`/knowledge/overview`、`/knowledge/documents`|7 条文档列表模式和 3 条阅读类模式共享视图。局部浅色、编辑器初始化、阅读宽度、目录滚动需协同|
|系统管理|5 / 5|`/system/users`、`/system/permissions`|`Permissions.vue` 有管理员条件按钮、520px 对话框、90px 标签列。复验角色、用户、权限、字典与审计表的禁用、隐藏和焦点|

## 评审结论

双主题可在现有架构内分批落地。优先解决浅色背景对比度、常驻深色导航、弹层继承和图表更新，再处理指标换行与页面密度。实际业务截图仍需获准的只读访问，尤其是含有业务数据的列表、详情、图表与拓扑。评审范围见[问题清单](OpsPilot-UI-Issue-Inventory.md)、[实施计划](OpsPilot-UI-Upgrade-Implementation-Plan.md)与[验收标准](OpsPilot-UI-Acceptance-Criteria.md)。
