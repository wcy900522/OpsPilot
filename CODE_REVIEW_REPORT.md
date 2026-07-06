# 代码质量审计报告

审计日期：2026-07-01

## 前端

技术栈：Vue3、Vue Router、Pinia、Element Plus、Vite、少量 TypeScript。

主要发现：
- Vue 文件大多仍为 JS/宽松 TS，类型覆盖不足。
- API 调用方式不统一：部分使用 `src/api/request.js`，大量页面直接 `import axios from 'axios'`。
- 存在两套 auth store：`stores/auth.js` 和 `stores/modules/auth.ts`。本次已让主布局使用 `stores/auth.js`，旧 store 后续应删除。
- 菜单生成逻辑在 `useMenus.ts` 和 `menuGenerator.ts` 有重复。
- `MainLayout.vue` 与 `DefaultLayout.vue` 并存，建议保留一个主布局。
- 构建主入口 JS 为 2,908.90 kB，说明 Element Plus、ECharts、公共依赖进入主包过多。

已修复：
- 统一主流程登录态 key。
- 修复登录成功跳转。
- 生产环境关闭菜单调试日志。
- 修复退出登录只清理旧 token 的问题。

## 后端

技术栈：FastAPI、SQLAlchemy 2.0、Pydantic、Alembic。

主要发现：
- API 数量较多，但部分路由重复或顺序风险明显，例如命令审计静态路由被动态 `{log_id}` 捕获。
- 多数接口只使用 `get_current_user`，未普遍使用 `require_roles` 或权限点校验。
- Windows 管理服务存在 mock 实现，不能作为生产运维能力。
- `session_recording_api.py` 原先引用不存在模型，属于导入级缺陷。
- 部分响应模型与实际返回不一致，例如 `Page` 缺少 `pages` 字段。
- 字典和操作日志页面原先没有后端 API 闭环。

已修复：
- 注册并改造会话录制兼容 API。
- 修复会话回放字段与下载响应。
- 修复 `Page.create` 分页响应。
- 修复权限授权写入字段。
- 新增系统字典模型、迁移和 CRUD。
- 新增操作日志查询 API。
- 修复命令统计和高危规则路由顺序。

## 重构建议

- 建立统一前端 API client，禁止页面直接使用全局 axios。
- 后端按领域拆分 router/service/schema，移除重复端点。
- 为每个菜单模块建立契约测试：页面调用 URL 必须存在于 OpenAPI。
- 为关键服务增加单元测试和数据库集成测试。

