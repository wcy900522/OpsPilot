# OpsPilot 知识中心运维手册

## 责任与发布治理

部署手册模板提供“负责人待指定”“待办”“最后核验日期”和“复核期限”字段。模板占位信息不是责任人配置。空间管理员应在文档治理信息中选择有效平台用户作为负责人，并在正文中逐项记录待办责任人和完成期限；正式运行前由业务负责人确认具名责任人。

文档负责人、草稿作者和复核人是不同概念。负责人对内容维护负责，作者编辑草稿，受控空间的复核人必须是另一名有发布权限的成员。平台范围的可见性只能由平台 `admin` 角色显式开启；新空间默认私有。受控空间应启用“强制异人复核”，启用后作者只能提交草稿修订到待复核队列，不能直接调用发布接口；复核人检查当前草稿后，通过审批动作创建不可变发布版本。作者再次保存草稿会使旧复核请求失效，需重新提交。

每份运行手册至少维护：

- 文档负责人及其有效平台账号。
- 未完成事项、各事项负责人和完成期限；没有待办时明确写“无”。
- 最近一次实际核验日期，以及下一次复核期限。
- 变更说明、验证结果和回退方案。

知识治理页的“到期复核”列表按文档复核期限筛选；“发布复核队列”仅向具备空间发布权限、且不是该草稿作者或最后编辑者的用户返回待复核内容。被退回的文档需修改并重新提交。修改空间可见范围或复核要求应由空间管理员执行并记录审计事件。

## 自动备份

systemd 每日 **02:30（Asia/Shanghai）** 运行 `opspilot-knowledge-backup.timer`。备份服务在一个 PostgreSQL repeatable-read snapshot 中取得附件元数据，使用事务级 advisory lock 暂停附件上传、复制和孤儿文件清理，同时以 `pg_dump --snapshot` 导出同一数据库快照。备份包包含 PostgreSQL custom dump、附件 tar.gz 和 SHA-256 清单。

备份仅写入本机目录：

```text
/work/my_cmdb/cloudcmdb/backend/data/knowledge-backups
```

目录权限为 `0700`，文件权限为 `0600`，服务用户为 `opspilot`。保留最近 30 天；超期备份在成功生成新备份后清理。最近一次备份状态保存在 `knowledge-backup-status.json`。`status=failed`、缺少成功时间、文件摘要错误或附件缺失均视为备份失败，需先修复并补跑：

```bash
sudo systemctl start opspilot-knowledge-backup.service
sudo systemctl status opspilot-knowledge-backup.service --no-pager
sudo cat /work/my_cmdb/cloudcmdb/backend/data/knowledge-backups/knowledge-backup-status.json
```

每周日 **04:00（Asia/Shanghai）** 运行 `opspilot-knowledge-restore-check.timer`。检查会校验备份摘要和附件内容，将 PostgreSQL dump 恢复到随机命名的隔离数据库，核对附件行和版本，再删除隔离数据库。结果写入状态文件的 `restore_check` 字段。恢复检查失败或隔离库未清理时不得标记为通过。

主机需安装与 PostgreSQL 16 兼容的 `pg_dump`、`pg_restore`、`createdb` 和 `dropdb` 客户端。两个 timer 仅连接应用当前配置的 PostgreSQL，不调用公网 HTTP，也不依赖异地对象存储。

## 隔离恢复步骤

1. 先停止 API 和调度器写入，选择一份状态为成功且 SHA-256 校验通过的备份。记录当前数据库名、附件目录和服务版本；不要覆盖原数据库或原附件目录。
2. 先在维护主机或隔离 PostgreSQL 实例建立新的空数据库，并使用备份 custom dump 恢复：

   ```bash
   createdb --host 127.0.0.1 --port 5432 --username opspilot --encoding=UTF8 opspilot_restore_check
   pg_restore --exit-on-error --no-owner --no-acl --host 127.0.0.1 --port 5432 \
     --username opspilot --dbname opspilot_restore_check database.dump
   ```

3. 将附件归档展开到新的临时目录；逐项按 manifest 校验文件 ID、大小和 SHA-256，设置目录 `0700`、文件 `0600`，并核对数据库 `knowledge_attachments` 行数和摘要。
4. 在隔离应用配置指向恢复数据库及附件目录后，执行登录、空间权限、文档读取、附件读取、复核队列和搜索抽样。确认迁移版本与附件引用完整。
5. 只有在正式恢复授权和切换安排明确后，才把服务配置切换到恢复数据。保留原数据库、原附件和恢复前备份，观察 API、调度器和审计日志；不要对原数据库执行 `pg_restore --clean` 或 Alembic downgrade。

## 已知恢复边界

目前自动备份只有本机受限目录副本；主机或磁盘损坏会同时失去生产数据和备份。备份文件尚未加密，密钥托管未配置。异地备份目标、加密密钥管理、正式 RPO/RTO 均未配置或审批，不能据此宣称满足灾备目标。每日计划时间和 30 天本机保留期是当前本机策略，不是 RPO/RTO 承诺。具名文档责任人仍需业务方指定；模板中的“待指定”不计为完成。

本轮不改变公网 HTTP 监听、反向代理或入口协议。
