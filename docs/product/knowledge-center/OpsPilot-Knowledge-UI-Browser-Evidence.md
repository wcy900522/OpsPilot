# 知识库浏览器证据

2026-12-14。截图与 JSON 在本机 `output/playwright/layout-knowledge-20261214/`，目录权限为 700。包含真实内容，不随静态站点发布。校验清单为 [SHA256SUMS](../../../output/playwright/layout-knowledge-20261214/SHA256SUMS)。

## 截图来源

Playwright 打开生产入口并经过登录保护。[登录页截图](../../../output/playwright/layout-knowledge-20261214/live-guard.png)来自实际入口。以下业务页面截图采用 Chromium 在页面内重新挂载对应版本 Vue 组件，使用内存路由、实际菜单配置和生产全局 CSS。组件测量脚本位于 `output/releases/layout-knowledge-20261214/frontend/measure.cjs`。脚本只读查询平台可读空间、已发布文档、管理员访问及收藏、内置模板，以这些记录提供组件输入，按账号角色推导按钮显示。它没有登录生产账号，没有调用生产知识库概览或写接口。由此无法验证实际身份授权、完整 API 输出、全部用户可见数据及登录后端到端流程。

## 桌面矩阵

| 浏览器视口 | 修改前展开 | 修改前折叠 | 发布后展开 | 发布后折叠 |
|---|---|---|---|---|
| 1280×800 | [前](../../../output/playwright/layout-knowledge-20261214/before-1280-open.png) | [前](../../../output/playwright/layout-knowledge-20261214/before-1280-closed.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1280-open.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1280-closed.png) |
| 1366×768 | [前](../../../output/playwright/layout-knowledge-20261214/before-1366-open.png) | [前](../../../output/playwright/layout-knowledge-20261214/before-1366-closed.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1366-open.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1366-closed.png) |
| 1440×900 | [前](../../../output/playwright/layout-knowledge-20261214/before-1440-open.png) | [前](../../../output/playwright/layout-knowledge-20261214/before-1440-closed.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1440-open.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1440-closed.png) |
| 1920×1080 | [前](../../../output/playwright/layout-knowledge-20261214/before-1920-open.png) | [前](../../../output/playwright/layout-knowledge-20261214/before-1920-closed.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1920-open.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-1920-closed.png) |
| 2560×1440 | [前](../../../output/playwright/layout-knowledge-20261214/before-2560-open.png) | [前](../../../output/playwright/layout-knowledge-20261214/before-2560-closed.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-2560-open.png) | [后](../../../output/playwright/layout-knowledge-20261214/live-2560-closed.png) |

补充截图包括[亮色](../../../output/playwright/layout-knowledge-20261214/live-1440-light.png)、[窄屏](../../../output/playwright/layout-knowledge-20261214/live-390-mobile.png)、[创建空间弹窗](../../../output/playwright/layout-knowledge-20261214/live-dialog.png)。

## 测量与复核

[原始基线](../../../output/playwright/layout-knowledge-20261214/before.json) → [全局容器调整](../../../output/playwright/layout-knowledge-20261214/layout.json) → [首页初版](../../../output/playwright/layout-knowledge-20261214/first.json) → [二次调整](../../../output/playwright/layout-knowledge-20261214/refined.json) → [发布后记录](../../../output/playwright/layout-knowledge-20261214/live.json)。初版存在测量样式干扰，跨模块容器以最终记录为准。

`measurements` 提供位置、宽度上下限、边距、Flex、Grid、溢出、变换与盒模型。`containers` 保存其他页面根容器检查。`productionGuards`、`actions`、`errors`、`network` 分别记录登录保护、组件交互、浏览器异常与失败响应。具体缺口见[回归报告](OpsPilot-Layout-Regression-Test-Report.md)。
