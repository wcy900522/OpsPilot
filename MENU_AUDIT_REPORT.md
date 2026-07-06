# 菜单系统审计报告

审计日期：2026-07-01

## 结论

菜单由 `frontend/src/router/index.ts` 派生，整体结构清晰，包含 7 个一级模块：资源总览、CMDB 管理、应用中心、CI/CD 中心、Kubernetes 中心、运维中心、系统管理。本次修复后，可见菜单均具备页面组件和主要 API 闭环。

## 菜单统计

- 路由条目：47
- 页面组件路由：41
- 隐藏路由：5
- 前端页面文件：46

## 一级菜单

- 资源总览：`/dashboard`
- CMDB 管理：`/cmdb/assets`、`/cmdb/accounts`、`/cmdb/sync-tasks`
- 应用中心：`/applications`、`/applications/environments`、`/applications/topology`
- CI/CD 中心：`/cicd/platforms`、`/cicd/pipelines`、`/cicd/releases`、`/cicd/approvals`、`/cicd/history`、`/cicd/rollback`、`/cicd/statistics`
- Kubernetes 中心：`/kubernetes/clusters`、`/kubernetes/namespaces`、`/kubernetes/workloads`、`/kubernetes/services`、`/kubernetes/ingress`、`/kubernetes/helm`、`/kubernetes/argocd`
- 运维中心：`/operations/resources`、`/operations/management`、`/operations/files`、`/operations/command-audit`、`/operations/login-audit`、`/operations/sessions`、`/operations/replay`、`/operations/permissions`、`/operations/statistics`
- 系统管理：`/system/users`、`/system/roles`、`/system/permissions`、`/system/dictionaries`、`/system/audit-logs`

## 已修复问题

- `App.vue` 使用旧 `token` 判断登录态，已移除重复检查，统一由 router guard 使用 `opspilot_token`。
- 登录成功跳转使用不存在的 `dashboard` 路由名，已修正为 `/dashboard`。
- 退出登录只清理旧 `token`，已改为调用统一 auth store。
- 生产环境菜单调试日志和菜单统计泄露内部结构，已限制到开发环境。
- 系统管理下 `数据字典`、`操作日志` 菜单原先 API 缺失，已补齐。
- 运维中心 `会话回放` 调用 `/api/ops/recordings` 原先后端未注册，已补齐兼容 API。

## 隐藏菜单

- `/cmdb/resources`：资源列表详情入口，合理隐藏。
- `/operations/windows-commands`、`/operations/windows-services`、`/operations/windows-files`：Windows 专项页面隐藏，符合“Linux/Windows 不拆两个一级菜单”的要求。

## 遗留风险

- 菜单权限目前主要依赖前端 meta 和登录态，后端未对所有菜单对应接口执行精细权限校验。
- `MainLayout.vue` 仍是旧布局样式文件，当前主路由使用 `DefaultLayout.vue`，建议后续删除或合并。

