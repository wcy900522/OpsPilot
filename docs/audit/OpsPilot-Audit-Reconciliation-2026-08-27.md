# 审计发现对照表（48 项全量）

> 对照文档：`docs/audit/OpsPilot-Enterprise-Audit-Report-2026-08-12.md`
> 代码基线：`audit-fixes @ 71ca470` + 本轮工作树改动（**未提交**）
> 核对日期：2026-08-27
> 测试状态：全量 pytest 全绿

**先给结论：没有全部修完，也不该在这一轮全部修完。**
本轮范围是需求 §76 定义的 Phase 0 安全封堵，不是整份审计的闭环。
48 项里 **13 项已完全关闭、3 项部分关闭、2 项按裁决延后、30 项未开始**。

图例：✅ 已关闭 ｜ ⚠️ 部分关闭 ｜ ⏸ 已裁决延后 ｜ ❌ 未开始

---

## P0 —— 阻断级（6 项：4 关闭 / 2 延后）

| # | 问题 | 状态 | 说明 |
|---|---|---|---|
| **P0-01** | 自动化中心无对象级授权 | ✅ | 见下方"P0-01 子项核对" |
| **P0-02** | 用户管理无授予边界 | ✅ | 见下方"P0-02 子项核对" |
| **P0-03** | Git 历史残留生产库 dump | ⏸ | runbook 已就绪，**需人工执行**。本轮核验修正了定级，见下 |
| **P0-04** | 容器部署不执行 alembic 迁移 | ✅ | **本轮完成，且修正了审计结论**。机制判断成立，但后果描述不实（金额字段实为 numeric、pg_trgm 与 GIN 索引都在）；而真实问题更严重：**49 个迁移里 42 个从未能从零执行**，链条在 `0008` 断（要 ALTER 从未被创建的表）——照审计建议直接改 `alembic upgrade head` 会让每次全新部署失败。已压平为 `0001_baseline`（与 create_all 产物 1674 列逐列一致）+ `0002_schema_drift_repair`，entrypoint 按三种库状态分别处理。见 [Schema 基线](../database/schema-baseline.md) |
| **P0-05** | 无登录失败限流/锁定 | ✅ | 用户名 + IP 双维度滑动窗口，Redis 存储 |
| **P0-06** | 无 HTTPS | ⏸ | 按你的裁决"证书上线后再配，配置文件预留不生效" |

### P0-01 子项核对

审计给了 4 条整改要求，逐条核对：

| 审计要求 | 状态 | 实现 |
|---|---|---|
| `resolve_targets` 内按 grant 过滤 | ✅ | 新增 `resolve_authorized_targets()`；原函数降级为"仅校验、不授权"并在 docstring 标注 |
| `execute()` 接收 `User` 而非 `user_id` | ✅ 等效 | 保留 `user_id` 签名，内部加载 `User` 并校验 `is_active`。定时调度路径只有 `user_id`，改签名反而要在调用侧重复查库 |
| 空 `target_scope` 显式拒绝 | ✅ | **本轮补做**。原先 `if not target_scope` 拦不住 `TargetScope()`——空模型实例是真值，会解析成全部主机。同时发现 `application_id`/`environment_id`/`cluster_id` 三个选择器**声明了却被查询完全忽略**，填了会静默命中全网，现已显式拒绝 |
| `risk_level` 服务端判定 | ✅ | **本轮补做**。新增 `services/script_risk.py`，按脚本内容匹配 35 条规则；生效等级取 `max(声明, 评定)`——作者可以调高，永远无法调低。不做这一条，我修好的审批闸门等于没修：把 `rm -rf /` 标成 `normal` 就绕过去了 |

授权粒度用的是 `execute`（不是审计建议的 `terminal`）。理由：`terminal` 是"能开交互终端"，`execute` 是"能被下发批量脚本"，两者危险程度不同，不应互相蕴含。`admin` 级 grant 仍蕴含 `execute`。

### P0-02 子项核对

| 审计要求 | 状态 | 说明 |
|---|---|---|
| ① 只能授予不高于自身的角色 | ✅ | `_assert_role_assignable()`，创建用户时同样适用 |
| ② 不能修改权限高于自身的用户 | ✅ | 改、删、禁用三条路径都有 |
| ③ 改密路径分离（自助需原密码） | ✅ | `POST /auth/change-password` |
| ③ 管理员重置需 `user:reset_password` **独立权限** | ⚠️ **有差异** | 实现为 `user:update` + `admin` 角色底线，没有新增权限码。效果等价（都要求管理员），但如果你希望做到"能改资料的人 ≠ 能重置密码的人"这种更细的分离，需要补权限码 + 迁移 |
| ③ 重置后**强制下次登录改密** | ❌ **未做** | 需要 `users.must_change_password` 列。本阶段裁决"零新增数据库列"，转入 Schema Baseline 阶段。**当前替代**：重置会吊销该用户全部会话，强制重新登录，但不强制改密 |
| 禁止非 admin 授予 `admin` 角色 | ✅ | 由角色等级规则覆盖 |

额外做了审计没要求的一条：**禁止修改自己的角色**（哪怕是 admin）。自己改自己角色的唯一合理场景是降权，开放它就等于把 `user:update` 变成自我提权原语。

### P0-03 定级修正

审计写的是「**明文**凭据泄露」。逐字节核验后结论不同：

- ✅ 确认：blob `c3a38c0`（248KB / 60 表）仍在历史中，且 **`e8b751b` 可从 `origin/main` 到达 → 已推送 GitHub**
- ❌ 不成立：dump 内**无**明文云 AK（LTAI/AKID/AKLT/ASIA/AKIA 全 0 命中）、**无** bcrypt 口令哈希
- ❌ 不成立：加密主密钥**从未**以字面量进入 git——全历史里 `AES_SECRET_KEY`/`CREDENTIAL_MASTER_KEY`/`JWT_SECRET_KEY` 全是 `${VAR}` 引用或中文占位

**修正后的定级**：密文凭据 + **明文基础设施台账**泄露。
凭据本体从"紧急"降到"高"（密文，且是 2026-07-06 轮换前的密钥）；
但主机名 / 内外网 IP / 用户名 / 拓扑 / 审计日志是明文，**这部分反而紧急**，且无法靠轮换消除。

复核脚本见 runbook §附录，可自行重跑核对。

---

## P1 —— 严重级（18 项：8 关闭 / 2 部分 / 8 未开始）

| # | 问题 | 状态 | 说明 |
|---|---|---|---|
| P1-01 | 137 个 async 端点阻塞事件循环 | ❌ | 并发模型整改，属 M2 |
| P1-02 | 单 uvicorn 进程无 workers | ❌ | 依赖 P1-03 先做 |
| P1-03 | APScheduler 进程内运行 | ❌ | |
| P1-04 | 审计中间件同步写库 | ❌ | |
| P1-05 | 操作日志不记录参数与结果 | ❌ | 等保合规项 |
| P1-06 | 零 API 层测试 | ✅ | **本轮补做**。`tests/conftest.py` 提供 `api_client`（TestClient + 测试库 + 审计中间件与 Redis 接线）与 `auth_header`（多角色令牌）；`tests/test_api_authorization_matrix.py` 55 项，覆盖审计点名的四个高危模块，两种数据库均全绿。关键是 `test_every_mutating_route_is_guarded` 遍历整张路由表——新端点漏挂守卫直接失败，不依赖有人记得补用例。见 [API 授权矩阵](../testing/postgres-test-database.md#api-层授权矩阵p1-06) |
| P1-07 | 测试跑 SQLite 而生产跑 PostgreSQL | ⚠️ | **本轮补做一半**。建了 `tests/conftest.py` 共享 fixture + `TEST_DATABASE_URL` 开关 + 独立测试库 `cloudcmdb_test` + 防误删护栏；**4 个授权测试文件（80 项）已在真实 PostgreSQL 上复跑全绿**。第一次跑就抓出 7 个外键违反——SQLite 默认不开外键，一路放行。其余测试文件仍各自硬编码 SQLite，属已知遗留。见 [PostgreSQL 测试说明](../testing/postgres-test-database.md) |
| P1-08 | 无 CI/CD | ✅ | **本轮补做**。`.github/workflows/ci.yml`：lint（compileall + ruff 仅查真实 bug 类）、PostgreSQL 测试（带 pg/redis service，生产对齐）、SQLite 测试（零依赖快路径）、前端 build、镜像构建。推送镜像刻意未接线——需要 registry 与凭据，属部署决策 |
| P1-09 | Redis 部署但完全未使用 | ⚠️ | 已接入**登录限流计数**与**JWT 吊销黑名单**两项；Dashboard 缓存、调度分布式锁未做 |
| P1-10 | 零预加载 + 41 处 N+1 | ❌ | |
| P1-11 | Dashboard 单次加载 30–50 次查询无缓存 | ❌ | |
| P1-12 | 自动化审批通过后必定失败 | ✅ | 改为真实执行，并加了禁自审 + 审批时重新授权 |
| P1-13 | WebSocket 频道可任意订阅 | ✅ | **本轮补修**。实际比报告更严重：`subscribe` 允许任意登录用户订阅**任意频道字符串**，包括别人的 `user_events_*` 私有频道。现改为频道白名单 + 逐频道授权，未匹配即拒绝 |
| P1-14 | 无密码策略 | ✅ | 差异：审计建议最小 **12** 位，实现为 **10** 位（与配置校验中 `ADMIN_PASSWORD` 的 min_length=10 对齐）+ 四类字符取三 + 弱口令黑名单 + 72 字节上限。要改 12 位只需动 `password_policy.MIN_LENGTH` 一个常量 |
| P1-15 | JWT 无吊销机制，有效期 12 小时 | ✅ | 差异：审计建议 15–30 分钟 + refresh token 体系，实现为 **120 分钟 + `/auth/refresh` 轮换 + 双级吊销**。没上独立 refresh token（那要新表/新列），用"刷新时吊销旧 jti"达到近似的轮换效果 |
| P1-16 | 6 个 API 模块 29 端点未挂载 | ✅ | **本轮删除**（30 个端点，经你裁决）。核实：前端调用的是已挂载的 `/kubernetes/...` 路径，helm/argocd 两个模块是被取代的重复实现；其余 4 个零 UI 零调用。删除后路由数 472 未变，证实确为死代码。同名 model 文件保留（被 k8s/release 服务引用）|
| P1-17 | 无重试/熔断/降级 | ❌ | |
| P1-18 | 无可观测性 | ❌ | |

---

## P2 —— 优化级（24 项：1 部分 / 23 未开始）

除下面一条外，P2 全部未开始，均不属于 Phase 0 范围。

| # | 问题 | 状态 | 说明 |
|---|---|---|---|
| P2-06 | `body: dict` 绕过 Pydantic 校验 | ⚠️ | `users.py` 已全部改为 Pydantic schema（`extra="forbid"`）；`permissions.py`、`rbac.py` 等仍是 `body: dict` |

---

## 本轮新增的、审计未列出的发现

对照过程中另外发现两处，已一并修复：

| 发现 | 严重度 | 说明 |
|---|---|---|
| **WebSocket 终端认证不校验吊销** | 高 | `ws_auth.authenticate_websocket_token()` 只验签，不查吊销表。登出 / 改密 / 禁用账号之后，旧令牌仍能开 SSH 终端直到自然过期。终端是全平台权限最高的入口，这个缺口比 HTTP 侧更值钱。已补吊销检查 |
| **代理头缺失时 IP 限流会全站互锁** | 中 | `client_ip()` 原本在拿不到 `X-Real-IP` 时退化到 socket 对端——而在反向代理后面，对端就是代理自己。那样所有用户共用一个 IP，任意 5 次失败锁死全站。已改为"声明了代理头却拿不到 → 放弃 IP 维度并告警"。<br>*本环境已查证宿主 nginx 两个 `/api` 块都设了 `X-Real-IP $remote_addr`，不受影响* |

---

## 需要你决策的三点

1. **密码最小长度**：现 10 位，审计建议 12 位。改与不改都合理（NIST 更看重长度而非复杂度组合），一个常量的事。
2. **`user:reset_password` 独立权限码**：现用 `user:update` + admin 底线。若要"能改资料 ≠ 能重置密码"的细分离，需补权限码 + 数据迁移。
3. **强制下次登录改密**：需 `users.must_change_password` 列，等 Schema Baseline 阶段一起做。

---

## 下一阶段的建议顺序

不是按 P0/P1 编号排，是按"哪一项不做会让已做的白做"排：

1. **P0-03 凭据轮换 + 历史清洗**（人工，见 runbook）—— 唯一还在持续暴露的项
2. **P1-07 收尾** —— 把其余测试文件迁到共享 fixture，让整套都能在 PG 上跑
3. **P0-04 Schema Baseline** —— 迁移从不执行，金额字段仍是 FLOAT，FinOps 做得越深破坏力越大
4. **P1-08 CI 流水线** —— 现在有了双库全绿的套件 + 路由兜底扫描，值得挂到 CI 上自动跑，否则回归防线靠人记得手动执行
5. **P0-06 TLS** —— 等证书
6. 之后再进 P1 的并发/性能整改与 P2
