# 问题修复闭环清单

审计日期：2026-07-01

## 1. 登录态 key 不一致

问题描述：`App.vue`、布局、router、auth store 混用 `token` 和 `opspilot_token`。  
影响范围：登录、刷新、退出、路由守卫。  
根因分析：历史 store 未清理，登录态迁移不完整。  
修复方案：移除 `App.vue` 重复检查，布局改用统一 `useAuthStore`，登录后跳转 `/dashboard`。  
修改文件：`frontend/src/App.vue`、`frontend/src/layouts/DefaultLayout.vue`、`frontend/src/views/Login.vue`。  
验证过程：执行 `npm run build`。  
验证结果：构建成功。

## 2. 生产环境菜单调试信息泄露

问题描述：生产环境重写 `console.log` 并输出菜单树。  
影响范围：前端性能、控制台噪音、内部路由信息泄露。  
根因分析：调试代码未限制开发环境。  
修复方案：使用 `import.meta.env.DEV` 包裹日志和菜单统计。  
修改文件：`frontend/src/main.js`、`frontend/src/composables/useMenus.ts`、`frontend/src/components/MenuItemRenderer.vue`、`frontend/src/layouts/DefaultLayout.vue`。  
验证过程：执行 `npm run build`。  
验证结果：构建成功。

## 3. 系统字典页面 API 404

问题描述：`/system/dictionaries` 调用 `/api/dictionaries/`，后端未实现。  
影响范围：系统管理数据字典。  
根因分析：页面先行开发，后端闭环缺失。  
修复方案：新增 `SystemDictionary` 模型、CRUD API、Alembic 迁移并注册路由。  
修改文件：`backend/app/models/system_dictionary.py`、`backend/app/api/system.py`、`backend/alembic/versions/0010_add_system_dictionaries.py`、`backend/app/models/__init__.py`、`backend/app/api/router.py`。  
验证过程：`python3 -m compileall backend/app`、`npm run build`。  
验证结果：编译和构建成功。

## 4. 操作审计日志页面 API 404

问题描述：`/system/audit-logs` 调用 `/api/audit-logs/`，后端未实现。  
影响范围：系统操作审计。  
根因分析：已有 `operation_logs` 表和中间件，但缺少查询 API。  
修复方案：新增 `/audit-logs/` 查询接口，读取 `OperationLog`。  
修改文件：`backend/app/api/system.py`、`backend/app/api/router.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

## 5. 会话录制路由未注册且引用不存在模型

问题描述：`SessionPlayback.vue` 调用 `/api/ops/recordings`，后端文件未注册且导入不存在的 `OpsSessionRecording`。  
影响范围：运维中心会话回放页面。  
根因分析：新旧录制模型设计不一致。  
修复方案：注册路由，并改为复用 `OpsSession`、`OpsSessionRecord`、`OpsCommandLog` 输出兼容数据。  
修改文件：`backend/app/api/session_recording_api.py`、`backend/app/api/router.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

## 6. 会话回放字段不存在

问题描述：`sessions_replay.py` 读取 `terminal_rows`、`terminal_cols`、`data`、`event_type`，但 `OpsSession`/`OpsSessionRecord` 无这些字段。  
影响范围：会话录像列表、详情、下载。  
根因分析：模型字段演进后接口未同步。  
修复方案：使用 `record_type`、`content`、`event_time` 字段，终端尺寸返回 `None`，下载改为 `StreamingResponse`。  
修改文件：`backend/app/api/sessions_replay.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

## 7. 权限授权字段错误

问题描述：权限授权接口写入不存在的 `created_by` 字段。  
影响范围：运维中心权限授权。  
根因分析：模型实际字段为 `granted_by`。  
修复方案：创建和批量授权改写 `granted_by`，列表也返回该字段。  
修改文件：`backend/app/api/permissions.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

## 8. 分页响应缺少 `pages`

问题描述：多个接口直接构造 `Page(items=...)`，缺少必填 `pages` 字段。  
影响范围：命令审计、登录审计、权限列表、会话回放列表。  
根因分析：未使用 `Page.create` 工厂方法。  
修复方案：统一改为 `Page.create(...)`。  
修改文件：`backend/app/api/audit.py`、`backend/app/api/permissions.py`、`backend/app/api/sessions_replay.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

## 9. 命令统计静态路由被动态路由捕获

问题描述：`/ops/command-logs/statistics` 可能被 `/ops/command-logs/{log_id}` 按动态参数匹配。  
影响范围：命令审计统计。  
根因分析：FastAPI 路由声明顺序不当。  
修复方案：在动态路由前声明 `/statistics` 和 `/risky-rules`。  
修改文件：`backend/app/api/audit.py`。  
验证过程：`python3 -m compileall backend/app`。  
验证结果：编译成功。

