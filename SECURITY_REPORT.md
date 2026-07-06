# 安全审计报告

审计日期：2026-07-01

## 结论

系统具备基础 JWT 登录、bcrypt 密码哈希、云凭据加密和运维凭据加密能力，但距离生产安全基线仍有关键缺口。上线前必须补齐密钥管理、登录限制、Refresh Token、RBAC 强校验、WebSocket 鉴权和 Windows/RDP 审计链路。

## 登录系统

现状：
- 密码使用 bcrypt 12 轮哈希。
- JWT access token 默认有效期 720 分钟。
- JWT secret 默认值仍在配置中存在 `CHANGE_ME...`。
- 无 Refresh Token、无 token 黑名单、无登录失败限制。

风险：
- 默认密钥如果未在生产环境覆盖，会导致 token 可伪造。
- 长 access token 有效期增大泄露风险。

建议：
- 生产强制检查 `JWT_SECRET_KEY`、`AES_SECRET_KEY`、`CREDENTIAL_MASTER_KEY` 不得为默认值。
- Access Token 缩短至 15 到 60 分钟，引入 Refresh Token 轮换。
- 增加登录失败限制和审计。

## 权限系统

现状：
- 已有 Role、Permission、OpsResourceGrant。
- 大多数 API 只校验登录态。

风险：
- 存在垂直越权风险：普通用户可调用管理接口。
- 存在水平越权风险：运维资源访问未全面校验授权关系。

建议：
- 管理类接口使用 `require_roles("admin")`。
- 运维中心资源访问必须校验 `OpsResourceGrant`。
- 前端菜单权限只作为展示，后端必须强制校验。

## 接口安全

已发现并需治理：
- `backend/app/api/terminal.py` WebSocket 使用 `eval(data)` 解析客户端消息，必须替换为 `json.loads`。
- WebSocket 终端连接 URL 未携带 token 校验，依赖已创建 session_id，仍需强化一次性票据。
- CORS 默认 `*`，生产应收敛到固定域名。

## 数据安全

现状：
- 云 AK/SK 使用 AES-GCM 加密。
- 运维密码/SSH 私钥使用 Fernet 加密。
- 前端云账号 SecretKey 编辑时支持留空不改。

风险：
- 运维凭据默认 fallback master key 存在开发默认值。
- 缺少凭据轮换和访问审计。

## 运维中心安全要求

未来堡垒机必须满足：
- SSH 审计、RDP 审计。
- 会话录像和回放。
- 命令审计、文件审计。
- 资源授权、时间窗授权、审批授权。
- 高危命令阻断或二次确认。

