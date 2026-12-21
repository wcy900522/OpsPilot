# OpsPilot 只读角色与双主题验收记录

同日后续版本更新了主题入口和登录页背景，当前入口指纹及回退步骤见 [login-flow-20261215 发布记录](OpsPilot-Login-Flow-Release-20261215.md)。

2026-12-15，正式前端已从 [dual-theme-20261215](OpsPilot-Dual-Theme-Release-20261215.md) 切换至 `viewer-ui-20261215`。本次以原正式版源码为基线，隔离构建并发布四个视图的调整。后端鉴权、数据库和凭据均未变更。

## 只读角色体验

| 视图 | 本次行为 |
|---|---|
| Kubernetes 集群 | 只有目录权限时显示“仅目录”，跳过实时探测。凭据审计要求集群全范围访问，行内管理操作还要求 `k8s:manage`。批量同步只包含获准管理且处于活动状态的集群。 |
| FinOps 账单 | 按 `finops:cost_sync` 显示“同步账单”，按 `finops:allocation_manage` 显示分摊“重新计算”。 |
| CMDB 资产 | 仅管理员可对单条资产发起云端刷新。只读用户仍可刷新列表。 |
| 云资源中心 | 未获 `cloud_resource:batch` 权限时隐藏行选择框和批量操作。 |

## 验证结果

完整 Vite 构建通过。[集群目录](../../../frontend/tests/components/cluster-inventory.cjs)、[账单只读](../../../frontend/tests/components/billing-reader.cjs)和[资产应用关联](../../../frontend/tests/components/asset-applications.cjs)组件测试通过。

| 环境 | 覆盖与结果 | 证据 |
|---|---|---|
| 本地候选版，模拟 `site_viewer` | 云账号、资产、同步任务、产品目录、云资源、应用、流水线、账单、集群共 9 页。每轮覆盖深浅双主题和 320、390、1024、1280、1366、1440、1920 px 七档宽度，共 126 组。两轮均通过。 | [测试脚本](../../../frontend/tests/e2e/viewer-theme.mjs)、[首轮](../../../output/playwright/viewer-ui-20261215/checks.json)、[复测](../../../output/playwright/viewer-ui-20261215-repeat/checks.json) |
| 本地候选版，模拟管理员 | 检查上述四个改动视图的管理入口可见性，未执行写操作。 | [复测记录中的 admin 项](../../../output/playwright/viewer-ui-20261215-repeat/checks.json) |
| 正式环境，未登录 | 通过本机 Nginx 验证登录页双主题共 14 组，检查刷新、键盘操作、跨标签同步、无效偏好及存储异常降级。129 个无动态参数的受保护视图均跳转登录并保留目标路径。未记录浏览器错误或业务 API 请求。 | [正式环境记录](../../../output/releases/viewer-ui-20261215/evidence/live/checks.json)、[登录页截图](../../../output/releases/viewer-ui-20261215/evidence/live/light-1440.png) |

本地切换主题未触发额外业务请求，产品目录保留了搜索值。早期检查曾测到一次横向溢出，两轮完整回归及 320 px 资产页直接刷新均未复现。复测时页面根节点和内容区最大横向溢出均为 0 px。已保存[资产页截图](../../../output/playwright/viewer-ui-20261215-repeat/assets-dark-320.png)和[集群页截图](../../../output/playwright/viewer-ui-20261215-repeat/clusters-light-320.png)。当前环境无法人工查看截图，页面验收依据为自动化断言和浏览器测量。

## 发布与回退

发布前将正式目录备份到 `/work/my_cmdb/backups/viewer-ui-20261215/dist/`。同级 `before.sha256`、`candidate.sha256` 和 `after.sha256` 分别记录发布前、候选版及发布后的文件指纹。先通过本机 Nginx 校验 132 个新增文件，再原子切换入口。候选版共 335 个文件与发布后清单一致，旧静态资源全部保留，正式目录从 6,731 个文件增至 6,863 个。

| 入口 | SHA-256 |
|---|---|
| 正式 HTTP 响应、正式文件及候选文件 | `58ccf64c69d4efb21aab405c50f539d68dd7c3b12795eeed24d45b84256db702` |
| 上一版备份 | `89cf70e5ee213bad80350a2b94f4a4b1c3f3cb89edde07ca1931b463de89d337` |

需要回退时，在 `/work/my_cmdb/cloudcmdb` 执行 `python3 output/releases/viewer-ui-20261215/rollback.py`。[回退脚本](../../../output/releases/viewer-ui-20261215/rollback.py)核对备份及当前入口指纹后原子恢复上一版入口，保留两版静态资源。若指纹不符，先核对后续发布记录。回退后复查入口指纹、登录页、静态资源、`/api/health/ready` 及调度服务。本次未执行回退。

## 待验收与运行状态

- 当前没有获授权的生产端到端测试会话。登录后的真实数据、角色菜单、集群连接和写操作仍待验证。写操作及远程会话应在授权隔离环境验收。
- 对[路由清单](evidence/routes.csv)中的远程桌面、知识空间详情、文档阅读、编辑和版本历史 5 条动态路径，以 `0` 作为占位编号请求本机 Nginx，均返回 HTTP 200，正文指纹与正式入口一致。尚未用浏览器验证这 5 条路径的登录跳转及真实记录加载。
- 登录页局部对比度抽测无法判定全站 WCAG AA 合规。
- 测试期间临时启用的 2 GiB 交换文件已停用并删除，临时目录已清理。仅保留原有 `/swap.img`。收尾时可用内存约 547 MiB，原交换区接近用满，低于再次启动浏览器测试所需的 1 GiB 可用内存。
- 收尾复查时正式入口返回 HTTP 200，API 就绪状态为 `healthy`，Nginx、API 和调度服务均在运行。独立的 `opspilot-tls-expiry-check.service` 在本次发布前已退出失败，需单独核查原因。
