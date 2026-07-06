# 性能测试与优化报告

审计日期：2026-07-01

## 验证结果

执行 `npm run build` 成功。构建结果显示：
- `frontend/dist` 总体积约 3.7 MB。
- 主入口 JS：2,908.90 kB，gzip 962.69 kB。
- 主 CSS：376.10 kB，gzip 51.70 kB。
- Vite 提示 chunk 超过 1500 kB。

执行 `python3 -m compileall backend/app` 成功。当前环境未安装 FastAPI，无法进行应用导入和接口运行测试。

## 前端性能问题

- 主包过大，Element Plus、ECharts、公共组件进入入口包。
- 页面虽然使用动态 import，但 vendor 未拆分。
- 大量页面直接导入 axios，影响统一缓存和错误处理。
- Dashboard 图表应按需加载，非首屏模块延迟加载。

优化方案：
- 在 `vite.config.js` 中配置 `manualChunks`，拆出 `vue-vendor`、`element-plus`、`echarts`、`xterm`。
- 图表组件按页面异步加载。
- 路由层增加 prefetch 策略，仅预加载高频页面。
- 静态资源开启 gzip/br 缓存。

## 后端性能问题

- 多数列表接口使用 offset 分页，数据量大时性能下降。
- 部分审计统计按请求实时聚合，缺少汇总表或缓存。
- 部分服务可能存在 N+1 查询，例如会话列表逐条统计命令数。

优化方案：
- 大表增加组合索引：时间、用户、资源、状态。
- 审计与统计数据做按日汇总。
- 对资源列表、Dashboard 统计增加 Redis 缓存。
- 高并发终端 WebSocket 与 API 服务拆分进程池。

## 数据库风险

- `operation_logs`、`ops_command_logs`、`ops_login_logs`、`ops_session_records` 会快速增长。
- 会话录制如果存数据库 Text，长期会造成表膨胀。

建议：
- 审计表按月分区。
- 会话录像落对象存储，数据库只保存索引和元数据。
- 建立保留策略：审计 180 天，录像 90 天，归档可配置。

