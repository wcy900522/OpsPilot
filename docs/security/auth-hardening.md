# 认证与授权加固说明

> 基线：`audit-fixes @ 71ca470`
> 本轮改动日期：2026-09-09
> 配套 runbook：[凭据轮换与 Git 历史清洗](./credential-rotation-runbook.md)

本文说明本轮 Phase 0 封堵改了什么、为什么这么改、以及运维上需要注意的地方。
每一项都有对应的回归测试，测试文件名列在小节末尾。

---

## 1. 高危入口的角色底线（临时封堵 → 变成常设机制）

### 问题

`require_permission(resource, action)` 只检查"有没有这条权限"。而 `user:update`
这一条权限同时意味着：改资料、**改角色**、**改密码**。于是任何被授予
`user:update` 的角色都可以：

- 把自己或同伙提到 `admin`；
- 直接重置管理员的密码，接管该账号。

`role:manage` 更直接——持有者可以给**自己所属的角色**加任意权限，一次请求完成
完整提权。权限不能给自己当守卫。

### 改法

`require_permission` 增加可选的 `min_role` 参数，在权限之上再加一道**角色等级底线**：

```python
current_user: User = Depends(require_permission("user", "update", min_role="admin"))
```

角色等级写在代码里（`app/api/deps.py: ROLE_LEVELS`），本轮**不加数据库列**：

| 角色 | 等级 |
|---|---|
| `admin` | 80 |
| `operator` | 50 |
| `viewer` | 10 |
| 通过 RBAC 界面自建的任何角色 | 10 |

自建角色一律按最低等级处理——不能靠起个叫 `superadmin` 的名字就跨过 `admin` 底线。

底线是**叠加**的，不是替代：既要有权限，也要够等级。

已加底线的接口：

- `PUT /users/{id}/role`（改角色）
- `POST /users/{id}/reset-password`（重置密码）
- `POST /roles/`、`PUT /roles/{id}`、`DELETE /roles/{id}`
- `PUT /roles/{id}/permissions`、`POST|DELETE /roles/{id}/permissions/{pid}`
- `POST /permissions/`

> 回归测试：`tests/test_user_privilege_escalation.py`
> 其中 `test_rbac_mutation_endpoints_all_carry_the_admin_floor` 会遍历 RBAC 的
> 全部变更端点，逐个断言 `min_role == "admin"`——新增端点漏加底线时测试会失败。

### 接口契约变化（前端已同步）

`PUT /users/{id}` **不再接受** `role` 和 `password` 字段（`extra="forbid"`，传了会 422）。
拆成三个接口：

| 操作 | 接口 | 权限要求 |
|---|---|---|
| 改资料 | `PUT /users/{id}` | `user:update` |
| 启停账号 | `PUT /users/{id}/status` | `user:disable` |
| 改角色 | `PUT /users/{id}/role` | `user:assign_role` + `admin` |
| 重置他人密码 | `POST /users/{id}/reset-password` | `user:reset_password` + `admin` |
| 改自己密码 | `POST /auth/change-password` | 登录即可，需验证原密码 |
| 改自己密码（兼容别名） | `POST /users/me/change-password` | 登录即可，需验证原密码 |

另外三条不变量：

- **不能改自己的角色**（哪怕是 admin）。自己改自己的角色唯一合理场景是降权，
  而开放这个操作就等于把 `user:update` 变成自我提权原语。降权请由另一名管理员执行。
- **不能授予高于自身等级的角色**，创建用户时同样适用（`POST /users/` 默认 `viewer`）。
- **不能操作等级高于自己的用户**（改、删都不行）。

---

## 2. 自动化执行的对象级授权

### 问题

这是整个平台最危险的一条权限链：自动化中心持有各主机的 root 级 SSH 凭据。
而 `resolve_targets(db, scope)` 的签名里**没有调用者身份**——只要拿到
`automation_execution:execute` 这条粗粒度权限，就能对**全部纳管主机**下发 shell 脚本。

对比之下，Web 终端和文件管理器早就在用 `OpsResourceGrant` 做按资源授权
（71ca470 修的 BOLA），自动化模块被漏掉了。

### 改法

新增 `AutomationService.resolve_authorized_targets(db, scope, actor, permission="execute")`，
所有执行路径改走它。原 `resolve_targets` 保留但降级为"仅做 scope 校验、不做授权"，
docstring 已明确标注。

授权语义：

- **显式点名的 `resource_ids`**：其中任何一台没有授权 → 直接 403，
  并在错误信息里列出被拒的资源 ID。
  （不能静默丢弃：调用者点名了这些主机，静默缩小执行范围等于悄悄改变了爆炸半径。）
- **标签选择器 `tags`**：只要匹配结果包含未授权资源，整单 403；不能静默
  改变用户提交的执行范围。
- `admin` 角色照旧全通过；`admin` 级 grant 蕴含 `execute`；
  `terminal` 级 grant **不**蕴含 `execute`。

覆盖到的执行路径（都汇入 `execute()`）：

| 路径 | 执行身份 |
|---|---|
| `POST /automation/execute` | 调用者 |
| `POST /automation/schedules/{id}/run` | 调用者 |
| 定时调度自动触发 | `schedule.created_by`（调度创建者） |
| `POST /automation/executions/{id}/approve` | 申请人（见下节） |

定时调度那条尤其重要：如果按"系统身份"执行，创建调度就成了绕过授权的后门。

配套：`RBACService.filter_accessible_resources()` 批量版检查，避免对 N 台主机
发 N 次查询；`ops/permissions/grant` 的许可词表新增 `execute`，前端授权页
已加"自动化执行"勾选项。

### 运维影响（重要）

`OpsResourceGrant` 里目前**没有任何 `permission='execute'` 的记录**。
所以改动生效后：

- `admin` 不受影响；
- 非 admin 角色在被显式授予 `execute` 之前**无法执行任何自动化任务**。

这既是"修复"也是"临时封堵"——默认拒绝，按需放行。上线后需要在
「运维中心 → 权限授予」里给相应人员/角色按主机授予 `execute`。

> 回归测试：`tests/test_automation_authorization.py`

---

## 3. 审批链

### 问题

`approve()` 有三个问题：

1. 谁都能审批自己提交的执行（无职责分离）；
2. 审批时不重新校验授权——请求在队列里排着的时候授权可能已被撤销；
3. 批准后**根本不执行**，固定写 `status=failed` / `exit_code=127`，
   错误信息说"执行器尚未配置"。但 `_execute_shell_over_ssh` 明明已经能用
   （直接执行路径一直在用它）。

第 3 点的实际后果比看起来严重：审批队列成了黑洞，于是操作者学会把脚本的
`risk_level` 调低来绕开审批——安全机制反向激励了绕过行为。

### 改法

- **审批人 ≠ 申请人**，否则 403。
- 批准时以**申请人身份**重新解析并重新授权目标；申请人已失效或已失去授权 → 拒绝批准，
  执行保持 `pending` 不变。
- 批准后走真实执行器，命令审计归属申请人（审批人只记录在 `approved_by`）。
- 驳回路径保留 comment，不写 `exit_code`。

> **这是一次行为变更**：批准从"什么都不做"变成"真的执行"。
> 这是审批工作流本来就该有的语义，但请在上线前确认待审批队列里没有积压的
> 陈旧请求——它们会在批准时真的跑起来。
> 检查：`SELECT id, execution_id, script_id, triggered_by, created_at FROM automation_executions WHERE approval_status='pending';`

### 3.1 风险等级改为服务端判定

审批闸门按脚本的 `risk_level` 决定是否需要审批。而这个字段原本由**脚本作者自己填**
——把 `rm -rf /` 标成 `normal` 就完全绕过了审批。闸门给自己发通行证，等于没有闸门。

`app/services/script_risk.py` 按脚本内容匹配 35 条规则给出等级：

- **critical**：`rm -rf /`、`mkfs`、`wipefs`、裸写块设备、fork 炸弹、`shutdown`/`reboot`、
  `iptables -F`、`DROP DATABASE`、对根目录 `chmod 777`
- **high**：递归删除、`curl|bash`、`base64 -d|sh`、改系统账号/口令、改 `authorized_keys`、
  改 sudoers/cron、停用服务、`kill -9`、递归改属主、清空日志、原地改 `/etc`、
  `TRUNCATE`/`DELETE FROM`、`kubectl delete`
- 其余为 **normal**（"没识别出危险构造"不等于"安全"，所以不给 low）

生效等级 = `max(声明, 评定)`：作者可以把自己的脚本调**高**，永远调不**低**。
评定在三处生效：脚本创建、脚本编辑（按当前内容重算）、执行时（权威判定）。

这是启发式，不是沙箱，**刻意偏向误报**——多一次审批只是多点一下，漏一个 `rm -rf /`
是一个机房。它是对象级授权之后的一层，不是替代。

### 3.2 执行范围不再允许"空即全网"

`TargetScope()` 是个真值对象，所以 `if not target_scope` 拦不住它，而空范围在查询里
会解析成**全部纳管主机**。另外 `application_id` / `environment_id` / `cluster_id`
三个选择器在 schema 上有、在查询里**根本没实现**——填了会被静默忽略，调用者以为
只圈了一个应用，实际圈了全网。

现在两种情况都显式拒绝：必须通过 `resource_ids` 或 `tags` 指定范围。

---

## 4. 登录限流

失败登录同时按**用户名**和**来源 IP** 两个维度计数，并在失败窗口内触发
1s → 2s → 5s → 10s → 30s 渐进退避。

| 配置项 | 默认 | 说明 |
|---|---|---|
| `LOGIN_MAX_FAILURES` | 5 | 阈值 |
| `LOGIN_FAILURE_WINDOW_SECONDS` | 900 | 计数窗口 |
| `LOGIN_LOCKOUT_SECONDS` | 30 | 最大退避时长 |

两个维度都要，因为它们防的是不同攻击：按用户名防单账号爆破，按 IP 防
"换账号不换来源"的撞库。成功登录只清零该用户名计数，不清理共享 IP 计数。

**客户端 IP 的取法**（`CLIENT_IP_HEADER`，默认 `x-real-ip`）：
内置 nginx 用 `proxy_set_header X-Real-IP $remote_addr` **覆写**该头，客户端伪造不了。
取值顺序是 `X-Real-IP` → `X-Forwarded-For` 的**最右**一项（我方代理追加的那一跳，
不是客户端提供的）。

只有 socket 对端位于 `TRUSTED_PROXY_CIDRS` 时才信任代理头；否则使用 socket
对端。代理头缺失或格式非法时也保留 socket 对端，不关闭 IP 维度保护。

> 后端如果直接暴露（前面没有反向代理），必须把 `CLIENT_IP_HEADER` 置空，
> 否则客户端可以自己发 `X-Real-IP` 绕过 IP 维度的限流。

> 回归测试：`tests/test_client_ip_resolution.py`

---

## 4.1 WebSocket 侧的两个缺口

HTTP 侧做完之后，WebSocket 侧还剩两处，本轮一并补上。

**① 终端认证不校验吊销**（审计未列出）

`ws_auth.authenticate_websocket_token()` 原本只验签名。于是登出、改密、禁用账号
之后，旧令牌**仍能开 SSH 终端**，直到自然过期。终端持有各主机的 root 级凭据，
是全平台权限最高的入口——这个缺口比 HTTP 侧更值钱。现已接入同一套吊销检查。

**② 广播频道可任意订阅**（P1-13）

实际情况比审计描述的更严重：`/ws/events/{user_id}` 的 `subscribe` 消息
直接拿客户端给的频道名去挂连接，**没有任何校验**——任意登录用户可以订阅
任意频道字符串，包括别人的 `user_events_*` 私有频道。

现改为频道白名单 + 逐频道授权，未匹配的频道名一律拒绝（fail closed）：

| 频道 | 授权要求 |
|---|---|
| `release_{id}` | `release:read` + 发布者/审批者/应用 Owner |
| `deployment_{id}` | `k8s:read` + 集群/Namespace 授权 |
| `user_events_{id}` | 本人或 admin |
| 其他任何字符串 | 拒绝 |

`/ws/releases/{id}` 与 `/ws/deployments/{id}` 两个端点也补了同样的校验。

> 回归测试：`tests/test_ws_auth_revocation.py`、`tests/test_ws_channel_authorization.py`

---

## 5. 令牌生命周期与吊销

### 问题

- JWT 有效期曾为 720 分钟（12 小时），当前默认 60 分钟并支持轮换刷新。
- 无吊销机制。`/auth/logout` 只是让前端丢掉令牌；被复制出去的令牌照旧有效到过期。
- 改密码、改角色、禁用账号都无法让已签发的令牌失效。

### 改法

**令牌本身**：每个令牌带 `jti`（唯一 ID）和 `iat`（签发时间）。
默认有效期 720 → **60 分钟**，代码会封顶更长的环境变量。前端在到期前 10 分钟自动调 `POST /auth/refresh`
续期（单飞，多个并发请求只发一次刷新），并在续期时吊销旧令牌——
泄露的副本会在真实客户端下一次续期时失效。

**两级吊销**（状态存 Redis，带 TTL，无需清理任务）：

| 机制 | Key | 触发场景 |
|---|---|---|
| 单令牌拒绝表 | `auth:revoked:{jti}` | `/auth/logout`、`/auth/refresh` 轮换掉的旧令牌 |
| 用户级 epoch | `auth:epoch:{user_id}` | 改密码、重置密码、改角色、禁用账号、删除账号 |

epoch 的语义是"在这个时间点之前签发的令牌全部拒绝"，等价于 `token_version`，
但**不需要加数据库列**（本轮的约束之一）。

比较用的是 `iat <= epoch` 而不是 `<`。因为 JWT 的 `iat` 只有秒级精度，
用 `<` 的话"与吊销发生在同一秒内签发的令牌"会完整存活 2 小时——正是吊销要防的事。
代价是恰好落在那一秒的登录会被拒一次、重试即可，这个交换是划算的。
（这个边界最初写成 `<`，是在完整套件里以时序相关的失败暴露出来的，
单跑那个测试文件反而通过——现在有专门的用例锁住它。）

`get_current_user` 在验签之后追加一次吊销检查。

### Redis 不可用时的降级

| `AUTH_SECURITY_FAIL_OPEN` | 行为 |
|---|---|
| `true`（仅显式 dev/test） | 开发/测试继续服务并打 WARNING |
| `false` | 拒绝认证 |

受保护环境默认 fail-closed；生产环境即使错误地设置 fail-open 也会被代码
拒绝。开发/测试只有显式配置并处于豁免环境时才可放行。

> 回归测试：`tests/test_auth_hardening.py`（含 fail-open / fail-closed 两种降级）

---

## 6. 口令强度策略

统一在 `app/core/password_policy.py`，所有设置口令的入口共用一份规则：

- 至少 12 UTF-8 字节；
- 上限 72 字节（bcrypt 的截断边界——超过部分会被静默忽略，造成虚假的强度感）；
- 小写 / 大写 / 数字 / 符号 四类里至少三类；
- 拒绝常见弱口令表。

覆盖：`POST /users/`、`POST /users/{id}/reset-password`、`POST /auth/change-password`。
前端 `views/system/Users.vue` 同步了同一套规则做即时反馈（仅提示，后端独立校验）。

---

## 7. TLS 与安全响应头 —— 预留未生效

按上线安排，证书暂不配置。

- 现状：`frontend/nginx.conf` 仅 `listen 80`，已有 `X-Content-Type-Options`、
  `X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy` 四个安全头。
- 预留：`frontend/nginx.tls.conf.example` —— 完整的 443 server 块、
  HTTP→HTTPS 跳转、ACME 校验路径、TLS 1.2/1.3 套件、OCSP stapling、
  HSTS、CSP、COOP/CORP。**文件扩展名是 `.conf.example`，不会被 nginx 加载。**
- 启用步骤、验证命令、以及"HSTS 先用短 max-age 试跑"的注意事项都写在该文件头部注释里。

**当前状态下必须知道的两件事**：

1. 平台是明文 HTTP 服务。Bearer 令牌、SSH 口令、AK/SK 都会在链路上明文传输。
   在证书就位之前，**不要把它暴露到不可信网络**（应仅限内网 / VPN / 跳板机可达）。
2. 安全头可以独立于证书先开——它们不依赖 TLS（只有 HSTS 依赖）。
   如需现在就加 CSP 等，从预留文件里把非 HSTS 的 `add_header` 搬到 `nginx.conf` 即可。
   本轮按"预留不生效"的要求没有动。

---

## 8. 上线前需要执行的动作

代码改完不等于生效，以下几项需要人工执行：

- [ ] `.env` 补齐新增配置（参考 `backend/.env.example`）：
      `LOGIN_MAX_FAILURES`、`LOGIN_FAILURE_WINDOW_SECONDS`、`LOGIN_LOCKOUT_SECONDS`、
      `AUTH_SECURITY_FAIL_OPEN`、`CLIENT_IP_HEADER`、`TRUSTED_PROXY_CIDRS`，并把
      `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` 从 720 改成 60
- [ ] 确认 Redis 可达（限流与吊销依赖它；不可达则按 §5 降级）
- [ ] 在「运维中心 → 权限授予」给需要跑自动化的人员/角色按主机授予 `execute`
      （否则非 admin 用户执行会被拒——这是预期行为）
- [ ] 清理 `automation_executions` 里陈旧的 `pending` 审批（§3 的行为变更）
- [ ] 通知使用方：会话有效期从 12 小时变为 60 分钟（前端自动续期，正常使用无感）
- [ ] 执行[凭据轮换 runbook](./credential-rotation-runbook.md)

---

## 9. 本轮**没有**做的事

明确记录，避免误以为已覆盖。逐项对照见
[审计发现对照表](../audit/OpsPilot-Audit-Reconciliation-2026-08-27.md)。

| 项 | 原因 |
|---|---|
| P0-04 数据库 Schema 基线 | 需要独立的 Schema Baseline 阶段，为赶进度动生产 Schema 是 No-Go 条件 |
| 管理员重置后强制下次登录改密 | 代码已实现并验证受限登录、本人改密、HTTP/WebSocket 拒绝和会话吊销；生产部署仍待验收，见 [2026-09-14 报告](./phase-0/Continuation-2026-09-14.md) |
| `must_change_password` 持久化 | 模型与迁移 `0004` 已存在；生产 Schema Diff、迁移及数据验收仍未执行 |
| `AES_SECRET_KEY` / `CREDENTIAL_MASTER_KEY` 轮换 | 需要重加密流程，属 runbook §2.4 的人工操作 |
| Git 历史清洗 | 必须排在凭据轮换之后，见 runbook §1 |
| TLS 实际启用 | 按裁决预留不生效 |
| P1-06 API 层测试底座（TestClient） | 已补端点级授权矩阵并纳入全量回归，完整回归 558 项通过 |
| P1-07 其余测试文件迁到 PostgreSQL | 4 个授权测试文件（80 项）已在真实 PG 上复跑全绿；其余文件仍各自硬编码 SQLite。见 [PostgreSQL 测试说明](../testing/postgres-test-database.md) |
| 作业模板保存时的目标授权校验 | 纵深防御项。模板本身惰性，执行时会被拦住，不是漏洞 |
| 自建角色的权限上限 | 角色等级只挡住"自建角色跨过 admin 底线"，不挡"admin 主动给自建角色授权" |
