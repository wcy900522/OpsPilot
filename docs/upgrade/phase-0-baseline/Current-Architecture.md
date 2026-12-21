# 运行源码基线 · 2026-11-30

`/work/my_cmdb` 是工作目录而非 Git 根。`cloudcmdb` 是实际仓库：`audit-fixes`，HEAD `71ca470c72590e23224b4f0d5f801ff302d2344e`。开始时 porcelain 478 条（246 修改、64 未暂存删除、6 已暂存删除、162 未跟踪条目，目录可能折叠）。不可用 HEAD 替代运行源码：例如 HEAD 登录页没有本地版本的 MFA 输入。分支 `feature/opspilot-ui-ux-vnext` 只登记可独立移植的增量，不是完整线上快照。

Vite → `frontend/src/main.js`（Vue、Element Plus、Pinia）→ `router/index.ts` → `layouts/DefaultLayout.vue` → 懒加载视图。`composables/useMenus.ts` 递归过滤 hidden、role、permission，并生成当前菜单路径。守卫负责页面会话及改密；后端 `backend/app/api/deps.py`、业务路由依赖负责最终授权。显示菜单不授予 API 权限。

读请求经过 `frontend/src/api/request.js` 的认证、响应解包和错误处理，到 FastAPI `backend/app/api/router.py` 下的领域路由、服务及 SQLAlchemy 模型。Dashboard 为跨域聚合，不是库存或账单权威；应用绑定、账单及集群对象各自有身份与权限域。
