# 最新生产就绪审核报告

生成时间：2026-07-03 15:10:58 CST

## 结论

本轮已完成最新代码盘点和高优先级补齐。运维中心的 SSH、SFTP 文件管理、Windows/RDP、凭据端口、审计导出、RBAC 权限边界、生产配置校验和前端安全问题已进入可交付状态。

本报告作为当前最新审核与交付记录，后续以 Git 最新提交为准。

## 本轮新增修复

- 注册 SSH 终端前端路由 `/operations/ssh-terminal`，服务器资源和服务器管理页的 SSH 入口改为真实跳转。
- SSH 终端页支持通过 `resource_id` query 自动预选服务器并加载凭据。
- 文件管理页支持通过 `resource_id` query 预选服务器；补齐压缩、解压、chmod 权限修改操作。
- 新增后端 `/api/ops/files/chmod` 接口，受 `ops:file_manage` 权限控制，并写入文件审计。
- 命令审计页补齐 CSV 导出，修复统计字段兼容问题，修复高危标记接口路径。
- 登录审计页补齐 CSV 导出。
- 统一服务器管理 `/api/ops/unified/*` 接口从“仅登录校验”收紧为细分 RBAC 权限。
- SSH 命令审计记录真实 `execution_time_ms`，并修复会话为空时可能触发的空指针。

## 已完成的关键能力

- 云主机 SSH 凭据支持自定义端口。
- Windows RDP/WinRM 凭据支持自定义端口，支持生成 `.rdp` 文件。
- SSH WebSocket 使用 token 鉴权，输入消息使用 JSON 解析，无 `eval`。
- SSH 私钥支持 RSA、ECDSA、Ed25519。
- SFTP 使用凭据中配置的 SSH 端口。
- 凭据、终端、文件、Windows、会话、审计均已接入运维 RBAC 权限。
- Kubernetes token 加密存储，TLS 校验默认开启。
- 前端会话回放移除 `v-html`，降低 XSS 风险。
- 前端 token key 统一为 `opspilot_token`。
- ECharts 升级至 `^6.1.0`，生产依赖安全审计通过。
- 生产配置要求显式提供敏感环境变量，避免默认弱密钥落地。

## 验证结果

- 后端编译：`./.venv/bin/python -m compileall -q app tests` 通过。
- 后端测试：`./.venv/bin/python -m pytest -q`，50 passed，16 个既有 `datetime.utcnow()` 弃用警告。
- 后端路由：应用导入成功，245 条路由，重复路由 0。
- 前端构建：`npm run build` 通过；仅保留 Vite 大包体积提示。
- 前端依赖安全：`npm audit --omit=dev`，0 vulnerabilities。
- 风险扫描：未发现 `eval(`、`v-html`、`verify=False`、`StrictHostKeyChecking=no`、固定 `execution_time_ms=0`。

## 生产部署注意事项

- 不要在生产环境使用默认密钥或默认密码。
- 必须配置：`POSTGRES_PASSWORD`、`JWT_SECRET_KEY`、`AES_SECRET_KEY`、`ADMIN_PASSWORD`、`CORS_ORIGINS`。
- 当前环境限制为仅使用 80 端口，本轮未启动新的服务环境。
- 前端构建存在大 chunk 提示，功能不受影响；后续可按路由或依赖拆分优化首屏体积。
- 代码中仍存在若干历史 `datetime.utcnow()` 弃用警告，当前测试通过，但建议后续统一替换为 timezone-aware 时间。
