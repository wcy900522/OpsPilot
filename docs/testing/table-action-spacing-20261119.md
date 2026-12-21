# 全站表格操作列间距与交互验收

## 覆盖与规格

盘点覆盖 58 个 Vue 文件中的 69 处专用操作列。59 处已使用公共组件和列宽，9 处直接渲染按钮，另有 1 处公共组件沿用局部列宽。所有专用操作列现已采用公共组件和列宽规范。

- 操作组采用 `inline-flex`，垂直居中，按钮外缘间距 14 px。点击区域高 32 px、宽至少 44 px。更多按钮的文字和箭头相距 6 px。
- 操作单元格左侧内边距 12 px、右侧 24 px。标准操作列宽 180 px，宽列 200 px。
- 行内操作沿用蓝色文字，危险、警告和成功操作使用各自的主题色。公共样式定义悬停、按下、键盘焦点、展开和禁用反馈。下拉菜单条目最小高度 32 px，图标与文字相距 8 px。
- `TableActions` 支持默认插槽，让已有按钮在同一操作组内复用样式和布局。页面既有条件、回调、确认流程和权限校验沿用原来的绑定。

## 修改文件

| 文件（相对于 `frontend/`） | 改动 |
| --- | --- |
| `src/components/common/TableActions.vue` | 公共间距、命中区域和交互状态，支持已有原生操作插槽。 |
| `src/components/common/listColumns.js` | 标准操作列宽调整为 180 px。 |
| `src/styles/list-pages.css` | 统一操作单元格内边距，移除重复的按钮尺寸规则。 |
| `src/views/applications/Architecture.vue` | 三处操作列接入公共组件和列宽。 |
| `src/views/cicd/Statistics.vue` | 接入公共列宽。 |
| `src/views/cloud-resource-center/Domains.vue` | 查看解析接入公共组件。 |
| `src/views/cmdb/Resources.vue` | 查看资源接入公共组件。 |
| `src/views/kubernetes/KubernetesOverview.vue` | 查看集群接入公共组件和列宽。 |
| `src/views/log-center/Audit.vue` | 查看审计详情接入公共组件。 |
| `src/views/log-center/Search.vue` | 查看日志详情接入公共组件。 |
| `src/components/cloud/ResourceTypeCatalog.vue` | 查看资源接入公共组件。 |

## 验证与发布

- 9 个修改的 Vue 单文件组件通过编译，Vite 正式构建通过。
- 使用 Chromium 打开 6 个实际页面路由，并在 390 px 下复查资产中心。各页实测按钮外缘间距 14 px、点击区域高 32 px，且两端均能命中对应按钮，间隔区域不会命中按钮。
- 测试了资产详情和刷新分别发出原有请求、刷新中禁用、键盘焦点反馈、应用编辑及删除菜单、流水线触发和同步禁用、资源归属条件与确认弹窗，以及云资源查看者的菜单权限。交互检查及截图使用模拟业务数据。 [候选验收记录](../../output/releases/table-action-spacing-20261119/candidate-validation.json)
- 正式版本 `table-action-spacing-20261119` 于北京时间 2026-11-19 14:08 发布。校验了 8 个入口和 287 个静态文件，API 健康检查通过。正式入口浏览器复测通过，应用管理实测间距 14 px、按钮高度 32 px。 [发布与备份记录](../../output/releases/table-action-spacing-20261119/release.json) · [正式浏览器记录](../../output/releases/table-action-spacing-20261119/production-browser.json) · [回退脚本](../../output/releases/table-action-spacing-20261119/release.py)

## 实际页面截图

| 页面 | 截图 |
| --- | --- |
| 华为云安全组资产（详情 / 刷新） | [桌面](../../output/playwright/table-action-spacing/huawei-cmdb-assets-1440.png) · [窄屏](../../output/playwright/table-action-spacing/huawei-cmdb-assets-390.png) |
| 云资源安全组（详情 / 更多） | [桌面](../../output/playwright/table-action-spacing/cloud-security-groups-1440.png) |
| 应用管理（编辑 / 更多 / 删除） | [桌面](../../output/playwright/table-action-spacing/applications-1440.png) · [展开菜单](../../output/playwright/table-action-spacing/applications-more-1440.png) |
| 流水线管理（触发 / 更多） | [桌面](../../output/playwright/table-action-spacing/pipelines-1440.png) |
| Kubernetes Pod（详情 / 更多） | [桌面](../../output/playwright/table-action-spacing/kubernetes-pods-1440.png) |
| 应用资源归属（确认 / 关闭） | [桌面](../../output/playwright/table-action-spacing/architecture-bindings-1440.png) |
