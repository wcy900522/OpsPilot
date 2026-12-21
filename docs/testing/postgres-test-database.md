# 在 PostgreSQL 上运行测试

对应审计发现 **P1-07**：测试跑 SQLite、生产跑 PostgreSQL，导致"测试全绿"不足以
证明生产可用。

---

## 为什么必须在 PostgreSQL 上复跑

SQLite 会**静默降级**生产代码依赖的若干构造，不报错、不告警，直接给出不同的结果：

| 构造 | PostgreSQL | SQLite |
|---|---|---|
| `CloudResource.tags[key].astext` | JSONB `->>` 取文本 | 近似模拟，类型与空值语义不同 |
| `gin_trgm_ops` 索引 | 索引加速模糊搜索 | 不存在，全表扫描 |
| `FOR UPDATE SKIP LOCKED` | 真正的行级跳锁 | 被忽略 |
| `NUMERIC` | 精确十进制 | 退化为浮点 |
| **外键约束** | 强制 | **默认关闭** |

最后一条不是理论问题。本轮把授权测试挪到 PostgreSQL 上跑，**第一次运行就抓出
7 个外键违反**——测试 helper 里硬编码了 `created_by=1`，而那个用户根本不存在。
SQLite 一路放行，PG 直接拒绝。

对象级授权的判定恰恰是"静默降级 = 安全漏洞而不只是 bug"的那类查询：
`resolve_authorized_targets` 的标签选择器走的就是 `.astext`。

---

## 用法

默认（SQLite，无需任何服务）：

```bash
cd backend
.venv/bin/python -m pytest tests/ -q
```

对齐生产（PostgreSQL）：

```bash
cd backend
# TEST_DATABASE_URL 由专用测试环境提供，不从应用 .env 读取生产凭据。
# 本项目既有专用 PG：127.0.0.1:55432，库名 opspilot_phase0_test。
# Redis 使用专用实例及 DB 15；测试键有随机命名空间，禁止 FLUSHDB。
export TEST_REDIS_URL=redis://127.0.0.1:56379/15
test -n "$TEST_DATABASE_URL" || exit 1
APP_ENV=test AUTH_SECURITY_FAIL_OPEN=false JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60 \
  .venv/bin/python -m pytest tests/ -q
```

### 测试库的准备（一次性）

```bash
docker exec cloudcmdb-pg psql -U cloudcmdb -d postgres \
  -c "CREATE DATABASE cloudcmdb_test OWNER cloudcmdb;"
docker exec cloudcmdb-pg psql -U cloudcmdb -d cloudcmdb_test \
  -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
```

---

## 安全护栏

`tests/conftest.py` 的 `engine` fixture 会 `drop_all` + `create_all`。
一个敲错的环境变量就足以清空真库，因此**库名必须自证是测试库**——
名字里要含 `test` / `ci` / `tmp` 之一，否则直接拒绝启动：

```
pytest.UsageError: TEST_DATABASE_URL points at database 'cloudcmdb', which is not
marked as a test database. The test suite drops and recreates every table —
refusing to run.
```

这条护栏本身也验证过：指向 `cloudcmdb` 会被拦下，生产库表数/行数不变。

---

## 隔离方式

- Schema 每个 **session** 建一次，不是每个测试建一次。
- 每个测试跑在一个事务里，结束时回滚。测试内部的 `db.commit()` 照常工作
  （通过 `join_transaction_mode="create_savepoint"` 落在 SAVEPOINT 上）。

副作用是快了很多：授权测试从"每个用例重建 26 张表"变成一次建表，
同一批用例 128 秒 → 2.5 秒。

> **SQLite 的坑**：pysqlite 不会自己发 `BEGIN`，还会隐式提交 DDL，
> 导致上面的回滚隔离失效（上一个测试的数据会漏到下一个）。
> conftest 里用了 SQLAlchemy 官方的 workaround：把事务控制权从驱动手里拿回来，
> 自己发 `BEGIN`。没有这一步，SQLite 分支会以"用户名唯一约束冲突"的形式炸掉。

---

## 现状与遗留

已接入共享 fixture、可在两种数据库上跑的：

- `test_api_authorization_matrix.py`（API 层授权矩阵，见下）
- `test_automation_authorization.py`
- `test_user_privilege_escalation.py`
- `test_ws_channel_authorization.py`
- `test_ops_resource_access.py`

其余测试文件仍各自定义 `db` fixture 并硬编码 SQLite，因此设了
`TEST_DATABASE_URL` 也不会切到 PG。**这是已知遗留**，逐个迁移到共享 fixture 即可
（删掉本地 `db` fixture 就行，conftest 会接管）。

2026-09-14：新完整回归进程在既有专用 PostgreSQL/Redis 配置下运行通过；详见
[本轮报告](../security/phase-0/Continuation-2026-09-14.md)。它包含本地 SQLite 夹具，
不是“全部用例均使用 PostgreSQL”的证据。`test_ops_resource_access.py` 当前仍有本地 SQLite
夹具，上方旧接入清单并不准确；迁移时需核对额外会话、线程和外键依赖，不能只删夹具后视为完成。

---

## API 层授权矩阵（P1-06）

`tests/test_api_authorization_matrix.py` 通过真实的 FastAPI 依赖链发请求，
覆盖审计点名的四个高危模块（users / rbac / automation / operations+permissions）。

每个受保护端点都被问同样三个问题：

1. 不带令牌 → **401**
2. 带令牌但无授权 → **403**
3. 带令牌且有授权 → **非 401/403**

带对象 id 的再加一问：访问他人对象 → **403 而不是 200**。

底座由 conftest 的两个 fixture 提供：

| fixture | 作用 |
|---|---|
| `api_client` | `TestClient`，`get_db` 指向测试库；**故意不用 with 形式**，避免 Starlette 跑 lifespan（会 seed 数据库、启动 APScheduler、去探活真实集群） |
| `auth_header` | `auth_header(user)` → 该用户的合法 Bearer 头 |

两个必须注意的接线点：

- **审计中间件**自己开 `SessionLocal`，不改就会写到 `.env` 里的真库。fixture 里同时
  关掉 `operation_audit_enabled` 并把 `SessionLocal` 指向测试库。
- **Redis 必须是同一个实例**。最初写成 `lambda: FakeRedis()`，每次调用返回新对象，
  吊销标记在请求之间丢失——于是"登出后旧令牌失效"这类测试会**假通过**。
  现在共用一个实例。

### 兜底扫描

`test_every_mutating_route_is_guarded` 遍历整张路由表，断言每个
POST/PUT/PATCH/DELETE 端点都挂了认证或授权依赖。这是唯一能防住"**下一个** P0-01"
的部分——新加的端点漏挂守卫会直接让这个文件失败，不需要有人记得补用例。

豁免只有两条，且都有配套断言：

| 路径 | 豁免理由 | 配套断言 |
|---|---|---|
| `/api/auth/login` | 必须匿名可达 | `test_login_is_the_only_anonymous_mutating_endpoint` 断言错误凭据仍返回 401 |
| `/api/ci-platforms/{id}/webhook` | Webhook 发送方无法携带 Bearer | `test_the_webhook_exemption_actually_verifies_signatures` 断言处理器确实调用了 HMAC 验签、用了 `compare_digest`、且密钥未配置时 403 |

第二条豁免的设计意图是：**豁免的是 bearer 认证，不是认证本身**。
如果哪天有人把验签调用删掉，那条路由就变成真正无认证的变更端点，配套断言会失败。
