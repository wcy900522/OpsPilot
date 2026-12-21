# Knowledge Center Phase 1 安全检查

## 已实现控制

- 所有写请求由 `require_permission('knowledge','read')` 先认证，领域服务再次查角色权限与空间成员角色；直接 URL、API、收藏、访问列表、搜索、版本、模板、导出、附件和关联对象入口均检查当前权限。
- 私有附件仅不透明随机 ID，不提供 URL 静态目录。文件名拒绝路径分隔符与控制字符；扩展名和内省签名验证，图像使用 Pillow 解码并重新编码为 PNG/JPEG/WebP，剥除原始尾随数据和 EXIF。PDF 限于 PDF 正文并拒绝危险活动标记。其余类型只接纳无 NUL 的 UTF-8 文本。响应设置 `nosniff`、`no-store` 和受限 CSP。
- Markdown 关闭 HTML、自动链接和不可信外链图片；渲染经 markdown-it 与 DOMPurify 标签/属性白名单。Vditor 预览开启 sanitizer 和关闭 HTML。附件图片从权限 API 获取 Blob，不产生不带 Bearer 的直接图片请求。外链仅允许 https/http/mailto，附 `noopener noreferrer nofollow`；代码仅按内置 highlight.js 语法渲染文本。
- Pydantic 请求拒绝未知字段和限制长度；查询值全为 SQLAlchemy bind 参数，LIKE 条件 escape；有限分页、文档大小、附件大小和数量限制。目录最多 1000 个、深度 30。复杂列表使用批量加载标签/空间，访问日志最多保留 100 项。
- 条件草稿 revision 更新和发布行锁保护并发；搜索只包含发布文档且 SQL 先过滤可见空间、生命周期，再产出计数/排序/摘要。权限撤销后派生入口即时变得不可读。
- 审计中间件将整个 `/api/knowledge/*` 参数记录替换为占位，并对附件下载记录安全只读事件；不存正文、凭据和查询内容。

## 测试要求和未证实事项

API 专项测试覆盖对直接正文、草稿、历史、导出、附件与关联的范围控制、成员撤销、恶意 SVG/PDF/文本、错误文件签名、附件越权和 XSS 标记。浏览器控制台、跨站/CORS/CSRF 检查、真实 PG 并发行为必须以当前这轮报告证据为准；没有实测的项目不可标通过。无 Cookie 的 Bearer API 使用现有认证架构，不新增隐式 cookie 授权；仍需在部署代理上确认 API CORS 与 Content Security Policy。


## 最终验证

正式 CSP 兼容图标加载已修复，主流程 7/7 与补充 5/5 浏览器检查通过；PostgreSQL 两连接同时写入/发布均一成功一冲突。正式入口跨域预检 400、匿名写入 401、只读写入 403、退出后令牌 401；临时验收身份已清理。具体证据与范围见 [最终验收报告](Knowledge-Center-Phase1-Acceptance-Report.md)。
