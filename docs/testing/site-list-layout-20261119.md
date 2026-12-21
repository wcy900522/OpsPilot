# OpsPilot 全站列表页改造

## 现状与方案

盘点使用 Vue 单文件组件模板和实际路由入口。现有筛选列表主要采用两种结构。一类使用 `ListWorkbench`，另一类在各页拼接筛选区、Element Plus 表格和分页器。局部固定控件宽度、全局右对齐与组件内边距叠加，导致同类页面换行、表格行高及操作留白不一致。标准页码分页和 Kubernetes 游标分页需要保留各自的请求方式。

沿用 `ListWorkbench` 作为完整的页面模板，提供 `DataTableCard`、`ListFilterBar` 和 `ListPagination` 供现有多区块页面单独组合。统一列类型与行操作组件，最后逐个核对分页位置、原有事件和代表性路由。

## 公共组件与规格

| 组件或样式 | 约定 |
| --- | --- |
| `ListWorkbench.vue` | 页面标题、筛选区、查询状态、主表格、分页、弹层。 |
| `DataTableCard.vue` | 提供 `header`、`filters`、默认表格内容和 `footer` 插槽。分页和批量操作进入同一个底栏。 |
| `ListFilterBar.vue` | 筛选控件高度按 38 px 配置。主搜索 296 px、选择器 176 px、短文本 156 px。行距 12 px、列距 14 px。右侧操作组按重置、查询排列，窄屏换行。支持原生表单及高级筛选。 |
| `listColumns.js` | 主名称起始 240 px，次要名称和长 ID 起始 190 px，地域和地址起始 170 px，负责人起始 160 px，状态 120 px，日期 180 px，数量 112 px。较长 Kubernetes 状态用 148 px。长文本优先用 Element Plus 溢出提示。 |
| `TableActions.vue`、`ResourceActionDropdown.vue` | 现有主操作优先显示，默认一个，支持两个。其余进入「更多」。主操作使用文字，二级菜单保留业务图标、状态及危险色。操作列基准宽度 160 px，双主操作或长文案用 200 px，单元格右侧额外留白。 |
| `ListPagination.vue` | 共用页码和每页条数组件，保留原有的跳页能力。游标分页使用相同底栏，保留 Kubernetes 原有上一页、下一页和游标参数。 |
| `list-pages.css`、`index.css` | 表头 44 px，默认行高 48 px，紧凑密度 40 px。多行内容可撑高。统一表格内边距、页脚和深色主题变量，收敛旧的全局操作右对齐及分页补丁。 |

## 修改文件与影响范围

共迁移 66 个页面组件、86 张管理表格（含抽屉、对话框、同页页签）、48 处标准分页或游标分页。云资源目录及资源搜索共用云资源列表，覆盖云主机、子网、安全组、云盘、负载均衡等类型。Kubernetes 资源浏览器覆盖节点、工作负载、网络、存储和配置中心等路由。

公共文件位于 `frontend/src/components/common/`，另有 `frontend/src/components/ResourceActionDropdown.vue`、`frontend/src/components/cloud/DomainDnsDrawer.vue`、`frontend/src/components/cloud/ResourceTypeCatalog.vue` 和 `frontend/src/styles/{index,list-pages}.css`。

| 模块与目录（均位于 `frontend/src/views/`） | 文件 |
| --- | --- |
| 应用与业务 · `applications/` | `ApplicationList.vue`、`BusinessSystems.vue`、`Environments.vue`、`Topology.vue` |
| 自动化 · `automation/` | `Approvals.vue`、`Executions.vue`、`Jobs.vue`、`Schedules.vue`、`Scripts.vue`、`Templates.vue` |
| 交付中心 · `cicd/` | `Approvals.vue`、`Pipelines.vue`、`Platforms.vue`、`Releases.vue`、`Rollback.vue` |
| 云资源 · `cloud-resource-center/` | `Domains.vue`、`Events.vue`、`History.vue`、`Operations.vue`、`Providers.vue`、`Resources.vue`、`Tags.vue`、`Tasks.vue` |
| CMDB · `cmdb/` | `Assets.vue`、`Resources.vue`、`SyncTasks.vue` |
| FinOps · `finops/` | `Billing.vue`、`Efficiency.vue`、`Governance.vue`、`Optimization.vue` |
| 容器平台 · `kubernetes/` | `Clusters.vue`、`KubernetesAccessGrants.vue`、`KubernetesArgoCD.vue`、`KubernetesDiscovery.vue`、`KubernetesExecAudit.vue`、`KubernetesHelm.vue`、`KubernetesResourceExplorer.vue` |
| 日志与审计 · `log-center/` | `Archives.vue`、`Audit.vue`、`Search.vue`、`Settings.vue`、`Sources.vue` |
| 监控与告警 · `monitoring/` | `AlertRules.vue`、`Alerts.vue`、`Certificates.vue`、`Dashboards.vue`、`Notifications.vue`、`Objects.vue`、`Settings.vue`、`Sla.vue`、`Targets.vue` |
| 主机运维 · `operations/` | `CommandAudit.vue`、`FileManager.vue`、`LoginAudit.vue`、`PermissionGrant.vue`、`ServerResources.vue`、`SessionManagement.vue`、`SessionReplay.vue`、`WindowsCommandAudit.vue`、`WindowsFileAudit.vue`、`WindowsServiceManagement.vue` |
| 平台管理 · `system/` | `AuditLogs.vue`、`Dictionaries.vue`、`Permissions.vue`、`Roles.vue`、`Users.vue` |

应用架构详情与各类驾驶舱的辅助统计表按其现有详情或分析布局展示。目录中的相关列表和选择器，以及应用拓扑的分页资源选择列表，使用对应的公共列表组件。

## 验证结果

- 74 个修改或新增的 Vue 单文件组件通过编译检查。48 处分页均位于对应的表格底栏。Vite 正式构建通过，共转换 2,586 个模块。
- Chromium 使用固定模拟 API 数据检查 12 条路由。1440 × 900 下检查应用管理、流水线、发布记录、云主机、Pod 和用户管理。对比页面实测表头 44 px，操作单元格右侧内边距 22 px，底栏 60 px。Pod 分页底栏完整显示在首屏。
- 通过应用搜索、重置、编辑、页码切换和每页条数切换，云主机「更多」菜单和 Pod 的游标续页。另检查子网、安全组、云盘、负载均衡、ConfigMap 和主机资源分页。390 px 下复查应用、云主机和 Pod，页面没有横向溢出。
- 交互检查覆盖模拟数据和模拟账号，浏览器未报告未捕获的页面脚本异常。候选构建与验证记录见 [candidate-validation.json](../../output/releases/list-layout-20261119/candidate-validation.json)。

## 截图对比

| 页面 | 改造前 · 1440 px | 改造后 · 1440 px |
| --- | --- | --- |
| 应用管理 | [截图](../../output/playwright/list-layout/before-applications-1440.png) | [截图](../../output/playwright/list-layout/after-applications-1440.png) |
| 流水线 | [截图](../../output/playwright/list-layout/before-pipelines-1440.png) | [截图](../../output/playwright/list-layout/after-pipelines-1440.png) |
| 发布工作台 | [截图](../../output/playwright/list-layout/before-releases-1440.png) | [截图](../../output/playwright/list-layout/after-releases-1440.png) |
| 云主机 | [截图](../../output/playwright/list-layout/before-cloud-ecs-1440.png) | [截图](../../output/playwright/list-layout/after-cloud-ecs-1440.png) |
| Kubernetes Pod | [截图](../../output/playwright/list-layout/before-kubernetes-pods-1440.png) | [截图](../../output/playwright/list-layout/after-kubernetes-pods-1440.png) |
| 用户管理 | [截图](../../output/playwright/list-layout/before-users-1440.png) | [截图](../../output/playwright/list-layout/after-users-1440.png) |

[应用管理 390 px](../../output/playwright/list-layout/after-applications-390.png) · [云主机 390 px](../../output/playwright/list-layout/after-cloud-ecs-390.png) · [Pod 390 px](../../output/playwright/list-layout/after-kubernetes-pods-390.png) · [云资源更多操作](../../output/playwright/list-layout/after-cloud-actions.png)

## 正式发布

`list-layout-20261119` 已于北京时间 2026-11-19 13:05 发布。发布校验覆盖 8 个入口和 286 个静态文件，API 就绪检查返回健康，未登录的用户资料请求返回 401。正式站点的 Chromium 冒烟检查验证访问保护、应用列表、分页栏和「更多」入口，其中应用列表使用模拟业务数据。

发布元数据记录了前后版本指纹及备份位置。回退脚本可恢复上一版入口 `dashboard-landing-20261118`，并校验恢复后的入口和 API。 [发布记录](../../output/releases/list-layout-20261119/release.json) · [浏览器记录](../../output/releases/list-layout-20261119/production-browser.json) · [回退脚本](../../output/releases/list-layout-20261119/release.py)
