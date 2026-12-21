# Knowledge Center Phase 1 架构

2026-12-09，用户授权全部 Phase 1，单主 Agent 串行。后续明确授权开发完成后更新正式环境，已完成迁移及发布。

实际仓库 cloudcmdb；起始 audit-fixes，HEAD 71ca470c72590e23224b4f0d5f801ff302d2344e，508 条 porcelain 记录。清单和将修改文件副本 output/knowledge-center/baseline。现分支 feature/knowledge-center-phase1。保留所有用户代码。唯一 AGENTS.md 已完整阅读；重任务经 run-guarded.sh。

Vue3 / Vite / Element Plus / Pinia；路由 metadata → useMenus，usePermission → /auth/me。FastAPI → service → SQLAlchemy2 → PostgreSQL，Alembic 源码 head 0012_shared_ssh_credentials。pytest/TestClient 默认隔离 SQLite，专用 PG 测试端口 55439；不使用生产数据测试。

现有 users/roles/permissions/role_permissions 无组织或团队成员实体。团队为知识空间元数据，授权使用负责人和显式成员，不根据同名团队推导权限。应用范围复用 FinOpsService.data_scope；资源范围复用 RBACService.require_resource_access；实体强外键关联且读取时检查两侧权限/生命周期。

现有 file_manager 是远程 SFTP，不适合知识文件存储；新增私有附件目录，Bearer 授权按当前发布/允许草稿/允许历史引用读取。审计复用 OperationLog 与 middleware，禁止写入正文及任意用户文本。

唯一内容源为 Markdown，可视化编辑序列化回 Markdown；读取禁止 HTML 并 DOMPurify 清理。独立草稿乐观锁；发布事务创建不可变版本、更新发布投影及倒排索引；自动保存不增加版本。

搜索使用同库中文字符/双字词及英文技术词倒排表，标题加权；SQL 查询先约束权限和发布状态。无需额外集群，预留搜索适配接口和索引重建，不引入向量或 AI。

继承现有 tokens.css 与 ICH 品牌，不修改全站品牌。首页以搜索、空间和内容为主，阅读树/正文/治理三栏。

## 实施补充

空间可见性补充明确的 `platform`（平台可读）选项，创建默认仍为 `private`。`platform` 只把已发布内容授予持有 knowledge:read 的平台用户；草稿、编辑、发布与管理继续要求显式成员角色。操作由空间管理员或创建者显式选择，禁止默认扩大可见范围。兼容 `members` 值用于已有成员空间。

Vditor 4.0.1（包内 MIT LICENSE）、markdown-it 15.0.3、DOMPurify 3.5.1、highlight.js 11.12.0 固定版本并写入 lockfile。可视化编辑用 Vditor；统一保存 Markdown，自动保存不重复存 HTML。Vditor 解析器/语言包/图标只从构建包含的本地资源载入；渲染与下载沿用后端授权。编辑器脚本按页面懒加载，不让首页加载编辑器运行时。

本轮浏览器运行依赖使用隔离 Python venv，核心依赖与项目 requirements 固定版本一致。由于共享主机内存限制，未安装本轮无需执行的可选云采集 SDK；真实完整应用路由、身份、数据库与服务仍运行，没有替换 API 返回或业务数据。云 SDK 回归单独在项目完整 venv 执行。

## 2026-12-10 治理、备份与检索补充

受控空间通过 `review_required` 强制第二人审批；提交请求绑定草稿修订，草稿变更使队列项失效，独立发布者在审批事务内生成版本。平台可读范围的扩大要求全局 `knowledge:manage`。

备份服务用 PostgreSQL 导出快照标识和附件 advisory lock 保持同一恢复点，日常产物限本机受限目录；周度恢复验证写入状态文件。trigram GIN 索引仅辅助现有倒排索引的 `LIKE` 短语过滤。异地目标、备份加密密钥托管、RPO/RTO 和具名手册责任人仍需业务/运维配置。
