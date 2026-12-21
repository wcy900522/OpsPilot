# Knowledge Center Phase 1 数据库设计

## 选择与部署

知识中心基础表位于 `0013_knowledge_center_phase1`；治理整改迁移 `0014_knowledge_governance_search` 增加复核记录、空间 `review_required` 标志和 PostgreSQL trigram 索引。所有 DDL 是显式 Alembic 变更，不能在迁移运行时导入 ORM metadata 动态建表。迁移只增加知识中心结构和模板内容，不改既有业务域表。迁移 downgrade 明确禁用：应用回退时保留 schema 与内容，以向前兼容方式恢复旧代码。

当前模型和数据表使用 PostgreSQL，测试默认 SQLite。发布要求必须用隔离 PostgreSQL 数据库检查实际 Alembic 升级与主键、外键、触发器、索引行为；SQLite 仅用于快速隔离业务测试，不作为 PG 迁移成功证据。

## 表与完整性

| 表 | 核心列和约束 |
|---|---|
| `knowledge_spaces` | 负责人 FK users RESTRICT；private/members/platform 检查约束；归档标记和修订号 |
| `knowledge_space_members` | `(space_id,user_id)` 复合主键；角色 reader/editor/publisher/admin 检查约束 |
| `knowledge_folders` | 空间 CASCADE；parent 自引用 RESTRICT；服务执行同空间、深度和循环校验 |
| `knowledge_documents` | 空间、目录、负责人 FK；状态检查；发布正文投影、发布版本号和乐观修订号 |
| `knowledge_drafts` | 文档一对一主键；自动保存修订号；工作态 tags JSON；编辑人 FK |
| `knowledge_document_versions` | `(document_id,number)` 唯一；发布者 FK；标题/Markdown/元数据/摘要/内容指纹 |
| `knowledge_attachments` | 随文档行级联；随机 32 位十六进制主键、长度、MIME、SHA256 |
| `knowledge_version_attachments` | 版本与附件复合键；附件 RESTRICT，发布引用通过版本保留 |
| `knowledge_tags` / `knowledge_document_tags` | `(space_id,name)` 唯一；文档/标签复合键 |
| `knowledge_relations` | document FK + application/resource 两种强 FK；互斥检查；对象级唯一键 |
| `knowledge_templates` | 唯一 code；四个内置键幂等初始化；revision 防冲突 |
| `knowledge_favorites` / `knowledge_visits` | `(user_id,document_id)` 隔离个人数据；访问最多留 100 条 |
| `knowledge_search_postings` | `(token,document_id)` 复合键；仅发布正文的倒排 token |
| `knowledge_reviews` | `(document_id,draft_revision)` 唯一；pending/approved/rejected/superseded 状态；提交者和独立复核者 FK |

版本快照用数据库触发器禁止 UPDATE，也禁止在文档仍有效时 DELETE。已在回收站的文档需要明确 purge 权限才能显式永久删除；级联删除在此状态允许。附件字节不会在知识数据恢复期自动删除。

## 并发、事务、索引

空间的行锁串行化目录树编辑；草稿依 `(document_id,revision)` 条件 UPDATE 防止旧会话覆盖。发布锁定文档并在单一数据库事务内生成版本、复制历史附件引用、更新只读发布投影及搜索倒排项。收藏、访问和成员权限独立事务写入。搜索按空间成员和状态先过滤，再对标题/正文 posting 排名与分页。

索引包括空间/状态/更新时间、空间/负责人、目录空间/父目录、版本文档、附件文档、标签空间、关联目标、posting document ID、复核队列状态/提交时间及 `knowledge_documents.search_text` 的 `gin_trgm_ops` GIN 索引。trigram 为倒排 n-gram 搜索的低风险辅助索引；基准结果按常见词和选择性短语分别记录，不承诺生产 SLO。

## 文件及恢复

运行时文件放在 `KNOWLEDGE_STORAGE_DIR` 私有目录，默认 `data/knowledge-attachments`，目录 0700、文件 0600；数据库仅存不透明 ID。图片解码再编码、去除元数据；其它类型检查字节/UTF-8/活动内容。下载不提供静态挂载，后端通过当前发布版本、草稿权限或已授权历史版本匹配引用后读取。

生产自动备份通过同一 PostgreSQL repeatable-read snapshot 与事务级 advisory lock 关联数据库和附件文件集；附件上传、复制、孤儿清理同样持有该锁。systemd 每日备份，保留期由 `KNOWLEDGE_BACKUP_RETENTION_DAYS` 配置，默认 30 天；每周将数据库恢复到新建隔离库并核验附件清单。孤儿清理工具 `python -m scripts.knowledge_maintenance orphan-files` 默认 dry-run；`--apply` 受同一备份锁保护，只移除超过配置保留期且数据库无记录的文件。
