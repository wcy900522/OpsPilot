# Knowledge Center Phase 1 API

所有接口位于 `/api/knowledge`，复用 Bearer 身份、`{code,message,data}` 响应与平台 API 错误封装；写入审计参数全部脱敏，回执只包含稳定业务实体类型/ID/操作。请求模型拒绝未知字段，分页最大 100；文档最大 512 KiB，附件默认最大 10 MiB，单文档默认 100 个。

| Method / path | 说明 / 权限补充 |
|---|---|
| GET `/overview`, `/spaces`, `/spaces/{id}` | 首页、空间列表、空间元信息；权限过滤 |
| POST `/spaces`, PUT/DELETE `/spaces/{id}` | 创建、乐观更新、空空间依赖检查/删除 |
| GET/PUT `/spaces/{id}/members`, DELETE `/members/{uid}` | 成员目录与角色；仅空间管理员 |
| GET/POST `/spaces/{id}/folders`, PUT/DELETE `/folders/{fid}` | 同空间目录、环检测、依赖检查 |
| GET `/documents`, `/search` | 统一分页过滤；仅发布正文搜索；支持 space/folder/tag/type/应用/资源/更新时间和 mine/favorites/recent/review/trash 等个人工作视图 |
| POST `/documents`, GET `/documents/{id}` | 草稿创建与受权限控制的内容读取；`draft=true` 取草稿，`inactive=true` 供有权回收站管理 |
| PUT `/documents/{id}/draft` | 依 revision 自动保存；不生成版本 |
| POST `/documents/{id}/publish` | 发布版本并更新当前发布投影和索引 |
| POST `/documents/{id}/copy`, `/move` | 复制成新草稿或跨空间移动；强制目标成员权限 |
| POST `/documents/{id}/lifecycle/{archive,delete,restore}` | 归档、回收站、恢复成草稿 |
| DELETE `/documents/{id}` | 仅 recycle bin 的 purge 权限可永久删除；附件字节延迟清理 |
| GET `/documents/{id}/versions`, `/versions/{n}`, `/compare` | 历史清单、完整版本、受控 diff |
| POST `/documents/{id}/versions/{n}/restore` | 写入新草稿，历史快照保持不可变 |
| PUT `/documents/{id}/governance` | 文档负责人、验证和建议复核日 |
| POST/DELETE `/documents/{id}/favorite`, POST `/visit` | 用户隔离的收藏/最近访问 |
| POST/DELETE `/documents/{id}/relations`, GET `/targets/{kind}/{id}` | 应用和 CMDB 实例双向关系；检查目标原有范围和生命周期 |
| GET/POST/PUT/DELETE `/templates` | 幂等内置模板与受管理自定义模板 |
| POST `/documents/{id}/attachments`, DELETE `.../{aid}`, GET `/attachments/{aid}` | 私有上传/引用保护/当前权限校验后的下载；可选 `draft`, `version`, `inline` 参数 |
| GET `/documents/{id}/export` | 导出 Markdown 文本，不渲染不可信 HTML |
| GET `/users` | 成员管理者限定的有效用户搜索，不返回账号凭据 |

空间角色和平台 RBAC 必须同时满足。各数据对象读取服务负责二次授权，隐藏入口和路由 metadata 不授予权限。不可见对象返回统一 not found，降低 ID 枚举风险。目标关联沿用应用 API 的 `app:read` 权限资源及 FinOps 应用范围，不因关系创建而新增任何授权；CMDB 资源要求现有 `cloud_resource:view` 及对象级 resource grant。
