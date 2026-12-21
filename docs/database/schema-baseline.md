# Schema 基线与迁移流程（P0-04）

> 核对日期：2026-08-28
> 基线：`0001_baseline` ＋ 漂移修复 `0002_schema_drift_repair`
> 旧迁移：归档于 `backend/alembic/versions_archive_pre_baseline/`（49 个，未删除）

2026-09-16 更新：现网 `cloudcmdb` 已在完整备份、schema-only 演练和受影响表均为零行的前提下，
从归档 revision `0049_app_resource_unify` 切换到 `0001_baseline` 并成功升级至
`0005_resource_filter_idx`。升级后与空基线列级比对为 **0 缺失列、0 类型差异、0 非空差异**；
仅保留 `permissions.created_at`、`pipeline_builds.created_at` 两项已知无害遗留列。备份保存于受限
权限的主机临时路径，迁移前未读取或输出业务数据。下方 2026-08-28 历史记录仍用于说明原有风险。
当前代码的 Alembic head 为 `0004_user_must_change_password`，链路中还包括
`0003_audit_log_details`。R4 已引用非空布尔列 `users.must_change_password`：迁移为存量用户回填
false 后移除服务端默认值，管理员重置设置 true，本人成功改密清除。发布新代码前必须核对现网
版本及 Schema Diff，经 DBA 审阅完成相应迁移。**本轮仅检查 head，未执行生产迁移或重新 stamp。**
旧版切换命令不能替代新的现网差异审阅，也不能直接套用本页历史版本号。

---

## 1. 审计说了什么，实际是什么

审计 P0-04 的**机制判断正确**，但**后果描述与实际不符**，而真实问题比描述的严重。

### 审计的说法

> `entrypoint.sh` 跑 `init_db`（`create_all`）而非 `alembic upgrade head`，
> 49 个迁移中所有 `op.execute()` 从未生效：`pg_trgm` + 4 个 GIN 索引缺失、
> 金额字段仍是 FLOAT 而非 NUMERIC……
> 建议：`entrypoint.sh` 改为 `alembic upgrade head`。

### 实测结果

| 审计断言 | 实测 | 说明 |
|---|---|---|
| 容器部署不执行 alembic | ✅ **成立** | `init_db` = `create_all` + 手写 ALTER，且**从不 stamp** `alembic_version` |
| `pg_trgm` 缺失 | ❌ 不成立 | 生产库已安装 |
| GIN 索引缺失 | ❌ 不成立 | 存在 12 个 |
| 金额字段是 FLOAT | ❌ 不成立 | 15 个金额列**全部是 `numeric`** |
| 建议改 `alembic upgrade head` | ⚠️ **会造成故障** | 见下 |

前三条不成立的原因：`create_all` 是按**当前模型**建表的，模型里金额本来就声明为
`Numeric`、GIN 索引也在模型里声明，所以新建库自然就有。另外这个生产库的
`alembic_version` 停在 `0049_app_resource_unify`，说明**有人手工跑过 alembic**。

### 为什么审计的建议会造成故障

在空库上实跑：

```
$ alembic upgrade head
...
Running upgrade 0007_add_audit_and_changes -> 0008_add_windows_management
sqlalchemy.exc.ProgrammingError: relation "ops_host_credentials" does not exist
[SQL: ALTER TABLE ops_host_credentials ADD COLUMN protocol VARCHAR(32) ...]
```

| | |
|---|---|
| 迁移链可执行到 | `0007`，建出 **26** 张表 |
| 断点 | `0008` 要 ALTER 从未被任何迁移创建的 `ops_host_credentials` |
| 模型定义 | **128** 张表 |
| 结论 | **49 个迁移里有 42 个从未能从零执行** |

迁移不是完整的 schema 历史，而是一串"假设 `create_all` 已经跑过"的增量补丁。
`create_all` 是承重的。直接把 entrypoint 改成 `alembic upgrade head`，
**每一次全新部署都会在 0008 挂掉**。

---

## 2. 真实存在的问题：schema 漂移

`create_all` 永不 ALTER 已存在的表。模型演进后，长期运行的库就和模型分叉了
（这正是 `ensure_columns()` 那堆手写 ALTER 存在的原因）。

对生产库做列级比对（1673 vs 基线 1674）：

```
MISSING in live (3) — 写入这些表会失败:
  - ops_windows_command_logs.updated_at
  - ops_windows_file_audit_logs.updated_at
  - ops_windows_service_logs.updated_at

TYPE MISMATCH (1) — 风险最高:
  ! ops_command_audit_unified.session_id: 模型=integer  生产=character varying

NULLABILITY MISMATCH (7):
  ~ ops_command_audit_unified.{created_at,updated_at}
  ~ ops_sessions_unified.{created_at,updated_at,protocol,session_type,duration_seconds}

EXTRA in live (2) — 无害遗留（都有 now() 默认值，不阻塞写入）:
  + permissions.created_at
  + pipeline_builds.created_at
```

### 其中两条是**线上活跃故障**

**① Windows 审计日志表根本写不进去。**
三张表的模型都用了 `TimestampMixin`（含 `updated_at`），而生产库这一列不存在。
ORM 每次 INSERT 都会带上 `updated_at` → PostgreSQL 报"列不存在" → 写入失败。
三张表**全部 0 行**，就是这个失败从外部看到的样子。

**② `session_id` 的类型和外键目标都不对。**
模型声明的是 INTEGER 外键 → `ops_sessions_unified.id`（整数主键）；
生产库是 VARCHAR 外键 → `ops_sessions_unified.session_id`（字符串业务键）。
指向的是**不同的列**，所以这不是简单的类型转换。

---

## 3. 采用的方案：压平基线

### 3.1 `0001_baseline`

从模型 autogenerate 出的单个全量迁移，替代那 42 个不可执行的增量补丁。
旧的 49 个迁移**归档不删除**（`alembic/versions_archive_pre_baseline/`），
以便追溯历史意图。

**等价性验证**（这是采用它的依据，不是承诺）：

| 验证 | 结果 |
|---|---|
| 空库上 `alembic upgrade head` | ✅ 一次跑通，建出 129 张表（128 模型 + `alembic_version`） |
| 基线产物 vs `create_all` 产物，列级比对 | ✅ **1674 列完全一致** |

### 3.2 `0002_schema_drift_repair`

修上面那三类漂移。每条语句都有 `information_schema` 守卫，因此：

- 在基线新建的库上是 **no-op**（实测执行后仍是 1674 列）
- 可重复执行

`session_id` 的修复走的是正规数据迁移，而不是强转：

```sql
-- 业务键 -> 代理主键，经临时列（PostgreSQL 不允许 ALTER ... USING 里用子查询）
ALTER TABLE ops_command_audit_unified ADD COLUMN session_id__int INTEGER;
UPDATE ops_command_audit_unified a SET session_id__int = s.id
  FROM ops_sessions_unified s WHERE s.session_id = a.session_id;
ALTER TABLE ops_command_audit_unified DROP COLUMN session_id;
ALTER TABLE ops_command_audit_unified RENAME COLUMN session_id__int TO session_id;
-- 外键重新指向 id
```

找不到对应会话的行置 NULL（该列允许），而不是删掉审计行——销毁证据比留空更糟。

**在生产库结构克隆上的验证**：

| 验证 | 结果 |
|---|---|
| `pg_dump --schema-only` 克隆生产结构 → stamp 基线 → `upgrade head` | ✅ 成功 |
| 修复后 vs 基线，列级比对 | ✅ 一致（仅剩那 2 个无害遗留列） |
| 受影响表数据量 | 全部 **0 行** → 本次修复零数据风险 |

### 3.3 新的 `entrypoint.sh`

按数据库状态分三种情况，**不猜**：

| 状态 | 动作 |
|---|---|
| 空库 | `alembic upgrade head`（基线建全部） |
| 有 `alembic_version` 且有值 | `alembic upgrade head`（正常增量） |
| **有表但未 stamp** | **停止启动**，打印操作指引 |

第三种是老 `create_all` 路径留下的库。自动 stamp 会把一个漂移的 schema 声明成"最新"，
把真实差异藏起来；自动 upgrade 会试图重建已存在的表。两种都比停下来更糟。

`init_db` 新增 `--seed-only`：只播种 admin 用户和默认角色权限，不碰 schema。
`create_all` / `ensure_columns` 保留但仅供开发临时建库，**不得用于受管环境**。

---

## 4. 生产库上线步骤（需要人工执行）

生产库当前 `alembic_version = 0049_app_resource_unify`，
而新的 head 是 `0002_schema_drift_repair`——版本号体系变了，必须显式改基线。

```bash
# 0) 备份（不可跳过）
docker exec cloudcmdb-pg pg_dump -U cloudcmdb -d cloudcmdb -Fc \
  > /safe/place/cloudcmdb-before-baseline-$(date +%Y%m%d).dump

# 1) 先在结构克隆上演练一遍（本文档 §3.2 的验证就是这么做的）
docker exec cloudcmdb-pg psql -U cloudcmdb -d postgres \
  -c "CREATE DATABASE cmdb_rehearsal OWNER cloudcmdb;"
docker exec cloudcmdb-pg pg_dump -U cloudcmdb -d cloudcmdb --schema-only --no-owner \
  | docker exec -i cloudcmdb-pg psql -U cloudcmdb -d cmdb_rehearsal

# 2) 确认漂移清单与本文档 §2 一致
python -m scripts.schema_diff \
  --baseline-url postgresql+psycopg2://cloudcmdb:PASS@localhost:5432/cmdb_baseline_apply \
  --ignore-table release_permissions --ignore-table strategy_history \
  --ignore-table strategy_rules --ignore-table user_roles

# 3) 改基线并升级（生产库）
docker exec cloudcmdb-pg psql -U cloudcmdb -d cloudcmdb \
  -c "DELETE FROM alembic_version; INSERT INTO alembic_version VALUES ('0001_baseline');"
alembic upgrade head

# 4) 复核：漂移应为零（除 2 个已知遗留列）
python -m scripts.schema_diff --baseline-url ... --ignore-table ...

# 5) 验证 Windows 审计日志已能写入
#    开一个 Windows 会话执行一条命令，确认 ops_windows_command_logs 有新行
```

### 那 4 张遗留表怎么处理

`release_permissions` / `strategy_history` / `strategy_rules` / `user_roles`
在生产库存在但模型里没有——是早期实现的残留。

**本轮不动它们**：删表是不可逆的，且需要先确认没有任何东西还在读。
建议单独确认后再清理，`schema_diff` 的 `--ignore-table` 就是为此留的口子。

---

## 5. 后续变更的正常流程

```bash
# 1) 改模型
# 2) 生成迁移
alembic revision --autogenerate -m "描述"
# 3) 人工审阅生成的迁移（autogenerate 会漏掉：表/列重命名、数据迁移、
#    CHECK 约束、以及任何需要 op.execute() 的东西）
# 4) 在空库和生产结构克隆上各跑一遍
# 5) 提交
```

**不要**再往 `init_db.ensure_columns()` 里加手写 ALTER。那个函数是这次漂移的来源，
保留它只是为了兼容尚未 stamp 的库。
