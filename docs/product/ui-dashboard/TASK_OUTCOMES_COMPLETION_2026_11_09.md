# 任务完成情况统计补全

2026-11-09 发布 `task-outcomes-20261109`。

## 根因与修复

正式库只读核查发现，24 小时统计窗口内 4 个同步任务状态为 `partial`，全部记录了结束时间。原统计将 `partial` 一律视为未分类，从小时趋势与完成分布中排除，并据此将整个统计标记为不完整、隐藏成功率。

现在将部分完成作为明确的完成结果：成功执行、成功同步、失败任务、部分完成分别统计。新增 `partial_tasks` 小时序列、`partial` 和 `completed` 汇总字段。成功率统一为成功 /（成功 + 失败 + 部分完成）。取消与进行中的任务仍不计入完成结果；云资源操作审计不与原任务重复累计。

修复窗口实测：成功 20、失败 4、部分完成 4，完成总数 28，未分类 0，成功率 71.4%。未改动数据库记录、结构或任务执行状态。

任务完成面板移除误导的“数据不完整，以下仅展示已分类的任务”提示，增加部分完成柱形和完成总数。运行信号趋势同步补齐部分完成汇总、曲线及成功率口径；移动端汇总采用两列布局。

真实缺少结束时间的历史任务仍单独计数，不伪造完成时间或归入某个小时；当前正式窗口不存在此类任务。接口失败或数据过期继续如实呈现。

## 修改文件

- `backend/app/services/dashboard_activity_service.py`
- `backend/tests/test_dashboard_task_activity.py`
- `frontend/src/components/dashboard/TaskOutcomes.vue`
- `frontend/src/components/dashboard/SignalTrend.vue`
- `frontend/src/types/dashboard.ts`

## 验证与证据

- 20 项后端回归通过，覆盖部分完成、全为部分完成、真实零任务、缺少结束时间、时间窗口、避免重复计数、接口授权和缓存授权。
- 26 项浏览器检查通过，覆盖正式数据快照、图表汇总与趋势一致性、成功率、混合任务、全部部分完成、零任务、1440/980/390px、缺少结束时间、过期和读取失败。
- 页面测试使用隔离 API 夹具，其中正常数据来自正式库只读快照；不冒充真实用户登录验收。
- 正式入口和接口授权 3 项 HTTP 检查通过，277 个静态资源逐一校验，API 就绪检查通过。
- 上线后 7 项正式入口浏览器检查通过，无脚本异常或资源加载失败；只读核对仍为 28 项、未分类 0，两项运行服务均为 active。
- 前端源文件与上一版本逐一核对，仅两个 Dashboard 组件和相应类型文件发生变化，侧栏等其他页面不变。

统计前后快照：`output/diagnostics/task-outcomes-20261109/baseline.json`、`candidate.json`、`after.json`。

测试结果：`output/diagnostics/task-outcomes-20261109/final-tests.log`、`output/playwright/task-outcomes-20261109/outcomes-check.json`。

截图：`output/playwright/task-outcomes-20261109/outcomes-real-data.png`、`trend-real-data.png`、`outcomes-390.png`。

发布记录：`output/releases/task-outcomes-20261109/release.json`。

## 回退

备份在 `/work/my_cmdb/backups/task-outcomes-20261109/`。保留新旧前端资源，原子切换入口。API 与调度服务重启加载统计代码；发布脚本在校验失败时恢复原代码和入口。

手动回退脚本：`output/releases/task-outcomes-20261109/rollback.py`，包含当前版本指纹检查，恢复原统计代码及旧前端入口，不修改数据库。脚本通过语法检查，未执行回退。
