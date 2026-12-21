# Knowledge Center Phase 1 部署与回滚

**Phase 1 已发布**：2026-12-09 完成 `0013` 生产增量迁移和发布，详见[最终验收报告](Knowledge-Center-Phase1-Acceptance-Report.md)。后续内容治理、自动备份和搜索整改使用独立增量迁移 `0014_knowledge_governance_search`，验收与部署结果以最新报告补记为准。

以下流程中的未授权、未构建描述记录早期状态；以本页顶部及最终验收报告为准。

## 发布检查

1. 从知识中心分支构建前端并执行授权测试；验证完成后按授权部署。
2. 对目标环境运行 schema-only 基线差异审阅，确认真实 Alembic head 与代码 revision；对备份恢复进行演练。
3. 确认数据库 revision 和候选迁移；`0013_knowledge_center_phase1` 提供知识中心基础表，`0014_knowledge_governance_search` 增加异人复核、复核队列、pg_trgm 索引和部署手册责任字段。新版本启动时仅通过幂等 seed 初始化模板。
4. 设置并备份 `KNOWLEDGE_STORAGE_DIR`，将附件存储目录加入仅服务账号可读写的私有备份。Web/nginx 不得映射该目录到静态 URL。
5. 构建前端后发布菜单、路由和页面；验证 `/api/knowledge/overview`、搜索、附件、应用与资源详情 Tab。

本轮生产迁移和发布已按后续用户明确授权执行；不包含无关业务数据变更。

## 回滚

- 菜单/路由回滚：恢复前端既有静态文件版本；新菜单不影响旧页面路由。保留新增前端 hashed assets 至常规缓存失效。
- 前端回滚：恢复之前静态构建产物；知识表、对象关系和附件不删除。
- 后端回滚：恢复兼容本 schema 的此前 API 镜像；新建数据只在知识中心；历史数据保留。旧后端忽略新增表。
- 数据库回滚：禁止 `alembic downgrade`、删表、清空表或重置 revision。该迁移 downgrade 有意失败。若迁移后必须回滚应用，保持 schema 0013，按 DBA 审核和备份恢复方案操作。
- 搜索：`python -m scripts.knowledge_maintenance rebuild-index` 是默认 dry-run；确认并取得备份后可追加 `--apply` 全量重建发布索引。应用索引失败时使用重建，文档正文版本不变。
- 附件：随数据库备份保留私有目录，应用回滚不清除附件。回收站恢复不会重拷贝附件。孤儿检查默认 dry-run；清理应等待大于配置保留期，再确认数据库不存在对应 attachment 行。
- 恢复操作：PostgreSQL 恢复到隔离库验证目标备份时间点和附件匹配后，经适用变更审批恢复。

自动备份周期、状态文件、每周隔离恢复检查及未配置的异地存储/加密/RPO/RTO 边界见[正式运维手册](../../operations/knowledge-center-runbook.md)。

本分支对应的冻结发布候选已完成生产部署与迁移。开发/测试环境部署手册与本报告的已验证命令和证据一起交付。


## 2026-12-09 续办验证入口

早期曾因资源不足暂停；当前最新候选已完成构建、复验及发布。进度、已有证据和可复跑命令见 [实施计划续办状态](Knowledge-Center-Phase1-Implementation-Plan.md#2026-12-09-续办状态)。`backend/scripts/knowledge_verify.sh` 提供后端、组件、构建和全量回归入口；必须置于仓库资源保护器下串行执行。最新前端候选默认输出到 `/tmp/knowledge-center-dist`，不替换正式静态入口。
