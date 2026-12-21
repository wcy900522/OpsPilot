# 权限矩阵

knowledge:read 进入模块；space_create 创建空间；write 编辑；publish 发布；manage 管理；purge 永久删除；template_manage 全局模板。平台权限与空间角色取交集，平台 admin 显式超级管理。

|操作|reader|editor|publisher|admin|
|---|---|---|---|---|
|发布阅读/搜索/附件/收藏/历史|是|是|是|是|
|创建/草稿/编辑/上传/目录|否|是|是|是|
|发布/版本恢复/关联/移动|否|否|是|是|
|归档/回收站/恢复|否|否|是|是|
|空间/成员管理|否|否|否|是|
|永久删除|否|否|否|是且有purge|

private 与 members 均仅负责人和显式成员可见，不存在默认 public。被撤权后派生入口实时失效；附件/历史先检查当前文档范围和生命周期。关联不会扩大任何一侧权限。

可见性实施补充：`private` 为默认；平台 `admin` 角色可显式设置 `platform`，仅增加已发布读取范围。`members` 为成员空间兼容值。不允许仅凭平台可读进入草稿、成员管理或发布操作。所有可见空间仍需 knowledge:read；平台管理者有可审计超级权限。

整改补充：从私有/成员范围扩大为 `platform` 必须具备全局 `knowledge:manage`。受控空间显式启用 `review_required` 后，作者只能把当前草稿修订提交到待复核队列；审批人必须具备该空间 `publisher` 或 `admin` 角色及 `knowledge:publish`，且不能是提交者或当前草稿最后编辑者。审批通过与发布在同一事务内完成。草稿更新会将旧队列项标为 `superseded`，不得审批旧修订。
