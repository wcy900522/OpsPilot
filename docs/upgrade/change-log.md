# 增量变更记录

2026-12-01 第三轮：资源详情使用 `ResourceEvents.vue` 按 UID、集群和 namespace 分页；资源浏览器修复历史游标，指定集群不可见时不替换目标。装饰动画使用演示模式偏好；工作模式下数值直接呈现，加载指示不再被全局限制播放一次。两项均未部署。

`9bf1d8d`：三个执行查询新增可选 `observed_at`；发布列表新增 `rollback_triggered`；告警列表接受 `critical,fatal`。首页与目的页同步筛选，治理摘要传递实际账期，成本总览增加对应风险明细。没有触发实际执行、发布、回滚或费用修改。

2026-12-01：`41e6238` 对发布详情增加可选 `build_id`，发布与流水线视图复用按需检索的日志阅读器；`ab52c20` 对齐统一审计页面权限、切换账号和角色时清空历史结果，只按已知外键提供对象入口；`afa1825` 调整资源及告警名称列并增加横向滚动测试。版本号对应源码差异档案，均未部署。

| 版本 | 运行源码文件（相对 cloudcmdb） | 接口与兼容 |
|---|---|---|
| 98a91c3 | docs/upgrade/phase-0-baseline、tools/inventory.cjs | 文档及只读 AST 解析器，无运行时影响 |
| 4d011db | frontend/src/components/common/StatusTag.vue、frontend/tests/components/status-tag.cjs | 样式及装饰圆点，无数据改动；使用现有 data-decorative-motion，不更改枚举 |
| 5264c7a | frontend/src/router/index.ts、frontend/tests/components/inventory-menu.cjs | 库存路由可见，仍需 cloud_resource:view，原预筛选路径保留 |
| 51d213e | frontend/src/views/monitoring/Alerts.vue、backend/app/api/monitoring.py、backend/tests/test_alert_drilldown.py、frontend/tests/components/alert-drilldown.cjs | GET /monitoring/alerts 认可既有 Dashboard 组合串；原参数、权限、响应不变；前后端配套使用 |
| f67df80 | frontend/src/views/Login.vue、frontend/tests/components/login-fields.cjs | 实际源码已修改。因 MFA 父版本尚未入库，提交保存精确源码补丁而非替换旧分支 Login.vue；登录 API 和 OTP 凭据协议未变 |

分支只是增量档案，不可代替或覆盖当前 checkout。没有变更数据库结构、部署配置、RBAC 或生产资源。

| 增量 | 实际修改的运行源码 | 接口/验收脚本 |
|---|---|---|
| ba9e258 | backend/app/api/sync_tasks.py、backend/app/services/{sync_task_service,dashboard_service}.py、frontend/src/views/{Dashboard,cmdb/SyncTasks}.vue | 同步列表可选 status、observed_at，原无筛选兼容；test_sync_window_drilldown.py、sync-drilldown.cjs |
| 012cf1f | frontend/src/views/Dashboard.vue、frontend/src/components/dashboard/SignalTrend.vue | 六个既有 GET 不变；dashboard-partitions.cjs |
| d4f0eff | frontend/src/views/Dashboard.vue、frontend/src/components/dashboard/PriorityPanel.vue、frontend/src/types/dashboard.ts | 三种已有失败状态列表，未增加写入入口；dashboard-execution-sources.cjs，复用 dashboard-partitions.cjs 的编译辅助函数 |
| fb39b1b | frontend/src/views/finops/Billing.vue | 复用 GET 的 page/limit/total；次级页按需读，不更改导出、重算或金额；billing-reader.cjs |

上述提交保存当前脏源码的精确差异及对应测试，不能把增量归档分支直接检出部署。

`d2174ed`：资源与告警标识、单告警已知字段，见 [列表试点](list-identity-pilot.md)。`cdc30b6`：`frontend/src/views/finops/Overview.vue` 区分缺失摘要与后端明确返回的零，缺失时不绘制优化进度或归属占比。复用既有 FinOps 格式化与反馈组件，无金额算法、权限或 API 变动。

`002c5e1`（I06）：实际变更 `frontend/src/views/finops/{Overview,CostAnalysis,Billing}.vue`、`frontend/src/api/finops.js`、`frontend/src/utils/finops-context.js`、`backend/app/api/finops.py`、`backend/app/services/finops_service.py`。既有账单读取和导出支持可选币种以及重复的 cloud_type；保留原单厂商和无筛选请求，数据权限不变。总览按页面标注显式请求 CNY；费用分析继承上下文，账单展示选定参考列和对应锚点月，不把跨年汇总视为整月明细。具体测试和回滚见对应登记。
### 512cf25 · 平台资源身份追溯

TASK-04/05/07/10，I04、I05、I17、I18。实际运行源码 `frontend/src/views/{cmdb/Assets,finops/Billing,monitoring/Alerts,cloud-resource-center/Resources}.vue`、`frontend/src/components/common/AssetReference.vue`；新增 `frontend/tests/components/asset-reference.cjs`。三个入口共用权限感知链接，只接受平台主键；CMDB 保留其它查询参数并读取精确对象，详情新增库存/漂移事实与按 ID 的变更历史入口。没有接口、权限、金额或数据库变更。
