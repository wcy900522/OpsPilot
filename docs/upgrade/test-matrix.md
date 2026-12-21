# 验收矩阵

2026-12-01 第三轮：前端 `tests/components/*.cjs` 串行 25/25，包括事件迟到、同名重建、403、游标往返、不可见集群不回退以及 Chromium 工作/演示/系统减弱偏好。后端 `tests/test_event_evidence_scope.py tests/test_kubernetes_access_service.py tests/test_kubernetes_event_service.py` 共 8/8；隔离数据库、模拟网关，未发出真实集群请求。构建保护器在编译前退出 75。

2026-12-01 第二轮：前端 `tests/components/*.cjs` 22/22。真实页面组件与合成读接口验证首页三来源、明细首次请求、移除条件重置页码、严重告警和同账期治理风险。后端 `test_alert_drilldown.py`、`test_execution_window_drilldown.py`、`test_release_views.py`、`test_sync_window_drilldown.py` 与 `test_cmdb_sync_safety.py::test_dashboard_governance_summary_reuses_finops_canonical_service` 共 11/11：隔离样本覆盖 UTC+8、窗口两端、未来记录、软删除、分页与无窗口兼容。正式构建预检再次退出 75，未启动编译；不是完整业务验收。

2026-12-01：保护器中串行执行 `tests/components/*.cjs`，21/21。新增 `build-evidence.cjs`（按需日志、筛选、分页）、`audit-evidence.cjs`（角色降权、切换账号与迟到响应）、`desktop-list.cjs`（真实 Chromium、Element Plus 合成表格，1280/1366/1440/1920px 固定名称，375px 不固定；等待表头与表体实际滚动同步再测量）。隔离数据库中 `tests/test_release_views.py` 和 `tests/test_data_exposure_controls.py::test_log_readers_and_auditors_have_separate_scopes` 共 8/8。完整前端构建在预检退出 75；可用内存采样 1308052 KiB，启动门槛 1835008 KiB。未取得候选产物；未验证正式用户路径。

2026-11-30 续办：`tests/components/*.cjs` 在保护器中串行执行，18/18。新增 asset-applications（翻页、迟到响应、权限变化）、mobile-navigation（真实 Chromium 外壳、合成菜单、八视口）、trend-samples（错序、时区、缺项、重复和零）、pod-diagnosis（Vue SSR、已知异常/无样本、日志入口权限）。后端隔离 SQLite 中 `test_application_service.py::test_reverse_asset_application_scope` 与 `test_ops_resource_access.py::test_cmdb_resource_compatibility_lists_and_details_require_view_scope` 为 2/2。完整构建两次均由保护器退出 75。无新产物、未演练线上切换、未测试真实 Pod、应用或账单。

所有实跑测试串行，经 `/work/my_cmdb/ops-diagnostics/run-guarded.sh`。前端命令从 `cloudcmdb/frontend` 运行；后端从 `cloudcmdb/backend` 运行。未开启新应用环境。

| 命令或检查 | 结果 | 证明的范围 |
|---|---|---|
| `node ../docs/upgrade/tools/inventory.cjs ../../docs/product/ui-audit/OpsPilot-UI-Issue-Inventory.md` | PASS | 基线时 AST 165 条路由，30 行映射；基线文档不是改造后的状态 |
| `node tests/components/status-tag.cjs` | PASS | Vue SSR + Chromium 实测 5 种状态、工作/演示/系统减弱、根元素不动；测试样本 |
| `node tests/components/inventory-menu.cjs` | PASS | 真实路由、菜单 composable、5 个类型、允许与拒绝两种前端权限输入；未替代 API 授权 |
| `node tests/components/alert-drilldown.cjs` | PASS | 编译页面 setup/watcher，测试替身记录首次组合状态、切换为 closed、清空，三次请求页码均为 1 |
| `env TEST_DATABASE_URL= TEST_REDIS_URL= .venv/bin/python -m pytest -q tests/test_alert_drilldown.py` | PASS，1 项 | 实际端点查询函数 + 临时 SQLite 事务样本；分页前总数、组合、软删除、严重度与单一状态；不是 HTTP 或真实用户权限测试 |
| `node tests/components/login-fields.cjs` | PASS | Vue + Element Plus + Chromium，375px，空账号、两字段错误关联、首错、MFA 模拟 challenge、44px 主按钮、网络请求为零；不验证实际认证成功 |
| 完整 Vite 构建 | BLOCKED | 原保护脚本退出 75，未编译，不是通过，也不能认定源码编译失败 |
| 已部署的匿名登录页 | PASS（仅 Before） | 官方入口 /login 返回 200；八种目标尺寸均无页面横向溢出及未捕获页面异常。截图见 screenshots/before/deployed-login。未登录、未调用业务接口；回环地址 403 不代表站点离线 |
| 候选版本 After、首次可读时间及真实路径 A–F | BLOCKED | 没有经验证构建和已授权的业务会话；不把组件测试或上线前截图当作上线效果 |
| `node tests/components/sync-drilldown.cjs` | PASS | 首次请求消费账号/状态/快照，清除时间或直达默认页面分别恢复正确参数及第一页 |
| `.venv/bin/python -m pytest -q tests/test_alert_drilldown.py tests/test_sync_window_drilldown.py`（测试数据库和 Redis 环境变量置空） | PASS，2 项 | 临时 SQLite、固定时钟；告警枚举、24h 两端、未来记录、两账号、分页、时区与零结果；未调用真实同步 |
| `node tests/components/dashboard-partitions.cjs` | PASS | 两个真实 SFC 编译；人为延迟、局部失败、重试清错、重复刷新、两个趋势标签与卸载后结果 |
| `node tests/components/dashboard-execution-sources.cjs` | PASS | 三源数值与路径、零/缺失/过期、两个入口及优先事项数值。尚未核对三个目标页面的真实权限与记录数 |
| `node tests/components/billing-reader.cjs` | PASS | 编译真实账单视图与请求状态组件逻辑；合成账期 2024-03，模拟总数 1201、第 22 页、筛选重置、迟到响应、零/错误/重试及次级标签 |
| 八个前端脚本顺序复跑 | PASS，8/8 | 全部复用当前项目依赖，未启动新服务，非全量工程回归 |

A：告警参数和分页已测，真实告警及同步分支待验。B：已验证菜单权限输入，厂商→实例→CI→应用待验。C：需要非默认账期/币种的账单样本；D：需要按 namespace 授权的异常 Pod；E：需要有真实构建关联的失败发布；F：需要带资源或应用外键的告警。C–F 均没有真实端到端结果。

续办：`node tests/components/list-identity.cjs`（375px Chromium + Vue 编译，无网络）、`node tests/components/finops-summary-states.cjs`（真实页面模板 SSR，失败、真零、部分字段与分组样本）均 PASS。包含两者在内的 10 个前端定向脚本通过资源保护器顺序复跑，10/10 成功。不是账单实测、整站视觉签收或候选构建。

I06 增量：现有环境保护器下，原十个前端脚本与 `node tests/components/finops-query-wire.cjs`、`node tests/components/finops-drilldown.cjs` 共 12/12 通过。前者检查实际 Axios 查询串；后者用 Vue 内存路由、编译视图和固定读响应验证 2024 年 2 月、年度窗口、双厂商、USD、实付以及返回。更新了 `billing-reader.cjs` 以覆盖首次路由读取。后端 `env TEST_DATABASE_URL= TEST_REDIS_URL= .venv/bin/python -m pytest -q tests/test_bill_query_context.py tests/test_alert_drilldown.py tests/test_sync_window_drilldown.py`：3/3。新增样本首次缺 product_name，补全必填字段后通过。以上未触发真实导出或账单写入，非浏览器业务 E2E。
### CMDB 引用增量

在已有运行源码目录，保护器串行执行全部 13 个前端定向脚本，13/13 通过。新增 `node tests/components/asset-reference.cjs`：Vue 内存路由与 SSR，测试 link/无权限文本/无外键、重复实例名、迟到响应、403、重试、关闭及非法 ID。后端以 `TEST_DATABASE_URL= TEST_REDIS_URL=` 运行 pytest `tests/test_ops_resource_access.py::test_cmdb_resource_compatibility_lists_and_details_require_view_scope` 及 `::test_cloud_history_and_reconcile_require_resource_scope`：2/2 通过，10 条 Pydantic 配置弃用警告。未读取真实账单、未发起云变更；不代表授权 E2E 或构建通过。
