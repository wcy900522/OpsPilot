# 凭据轮换与 Git 历史清洗 Runbook

> 适用范围：OpsPilot（`git@github.com:wcy900522/OpsPilot.git`）
> 状态：**待执行**，需要人工操作云控制台/主机，不能由代码变更完成
> 最后核验：2026-08-25，基线 `audit-fixes @ 71ca470`

---

## 0. 先看结论：本次核验修正了审计报告的严重度判断

审计报告把"git 残留 dump"列为 P0「凭据明文泄露」。逐字节核验后，实际情况是
**"密文凭据 + 完整基础设施台账泄露"**，比明文泄露轻，但依然必须处置。

### 已确认的事实

| 项 | 核验结果 | 核验命令 |
|---|---|---|
| 泄露文件 | `backups/cloudcmdb_before_key_rotation_20260706_124518.dump`，248,054 字节 | `git cat-file -s c3a38c0` |
| 引入提交 | `e8b751b`（"1万资源以内的主要瓶颈…"） | `git log --all --diff-filter=A --name-only` |
| 删除提交 | `8245f5a`（"remove unnecessary delivery reports and backups"） | 同上 |
| 是否仍可达 | **是**。工作树已无此文件，但 blob 仍在历史中 | `git rev-list --all --objects \| grep backups/` |
| **是否已推送远端** | **是**。`e8b751b` 可从 `origin/main` 到达 | `git branch -r --contains e8b751b` |
| 内容规模 | 60 张表，含 `cloud_accounts`、`ops_host_credentials`、`ci_platforms`、`users`、`ops_resource_grants`、`cloud_resources`、各类审计日志 | `git cat-file -p c3a38c0 \| strings \| grep '^COPY public\.'` |
| 明文云 AK | **未发现**。`LTAI`/`AKID`/`AKLT`/`ASIA`/`AKIA` 前缀均 0 命中 | 见下方复核脚本 |
| 明文 bcrypt 口令哈希 | **未发现**（0 命中 `$2a$/$2b$/$2y$`） | 同上 |
| 加密主密钥是否也进过 git | **没有**。全历史中 `AES_SECRET_KEY` / `CREDENTIAL_MASTER_KEY` / `JWT_SECRET_KEY` 的出现形式全部是 `${VAR}` 引用或中文占位（"替换为 openssl rand -hex 32"） | `git log --all -S"CREDENTIAL_MASTER_KEY=" ...` |

### 由此得出的处置定级

1. **凭据本体（AK/SK、SSH 口令/私钥、CI Token）**：dump 里是密文，且是 **2026-07-06 密钥轮换之前** 的密文
   （文件名 `before_key_rotation` 即为此意），当前主密钥解不开它。前提是**旧主密钥已销毁**。
   → 定级 **高（不是紧急）**：仍应轮换，因为"密文 + 将来某天密钥泄露"= 追溯性失陷。
2. **基础设施台账**：主机名、内网/公网 IP、用户名、资源清单、拓扑、登录与命令审计日志，
   **全部是明文**。
   → 定级 **紧急**：这是一份现成的攻击路线图，且无法通过"轮换"消除，只能靠删除历史 + 评估已被谁读取。
3. **users 表**：本次未发现 bcrypt 哈希（可能当时表为空），但仍按"账号枚举已泄露"处理。

### 必须先回答的一个问题（决定后续所有节奏）

**`github.com/wcy900522/OpsPilot` 仓库当前是 public 还是 private？**

- **public** → 视为已被公开抓取（GitHub 事件流、第三方镜像、代码搜索引擎均会索引）。
  §1 到 §5 全部执行，且必须假定 IP/主机名台账已外泄，对应主机的暴露面要单独收敛。
- **private** → 只需评估协作者与 fork 范围，§1 可按计划窗口执行而非应急执行。

> 没确认这一点之前，不要开始清历史 —— 清洗本身会改写远端，
> 在 public 情况下反而会惊动关注者，且不会让已被抓取的副本消失。

---

## 1. 顺序不能变

```
① 确认仓库可见性 + 评估读取范围
        ↓
② 轮换凭据（云 AK/SK → CI Token → Webhook Secret → 主机凭据）
        ↓
③ 验证旧凭据已失效     ← 这一步不能跳，"以为轮换了"是最常见的失败模式
        ↓
④ 检查异常调用（用旧凭据的调用记录）
        ↓
⑤ Git 历史清洗（本地 → 远端 force push）
        ↓
⑥ 远端 / fork / GitHub cache / 第三方镜像清理
```

**为什么清历史必须排在轮换之后**：清洗会 force push、改写所有 commit SHA、
让协作者必须重新克隆。这个动作很显眼。如果凭据还有效，攻击者看到仓库被
紧急改写，等于收到"赶紧用手上的凭据"的信号。先让凭据失效，清洗就只是收尾。

**同理，②里也有顺序**：先轮换云 AK/SK（影响面最大、可被用来横向移动），
再 CI Token（可被用来往生产投毒），最后主机凭据（需要逐台操作，最慢）。

---

## 2. 轮换清单

先列出实际需要轮换的对象。不要凭记忆，用系统自己的数据出清单：

```sql
-- 云账号（AK/SK）
SELECT id, name, cloud_type, status, created_at FROM cloud_accounts ORDER BY id;

-- 主机凭据（SSH/Windows 口令与私钥）
SELECT c.id, c.resource_id, r.instance_name, c.protocol, c.auth_type, c.username, c.last_used_at
FROM ops_host_credentials c LEFT JOIN cloud_resources r ON r.id = c.resource_id
WHERE c.status = 'active' ORDER BY c.id;

-- CI 平台 Token
SELECT id, name, platform_type, base_url, status FROM ci_platforms ORDER BY id;
```

### 2.1 云账号 AK/SK

对 `cloud_accounts` 里的每一条：

1. 云控制台新建一对 AK/SK（**新建，不要"重置"**——重置会让旧的立刻失效，
   而此时平台还在用旧的，会造成同步任务中断）。
2. 新 AK 的权限按最小化重新授予，不要照抄旧的。
3. 在 OpsPilot「云账号管理」里更新为新 AK/SK，点"测试连接"确认通过。
4. 跑一次该账号的资源同步，确认成功。
5. **然后**才在云控制台禁用旧 AK（先禁用观察 24–48h，再删除）。
6. 记录：账号名、旧 AK 前 8 位、新 AK 前 8 位、禁用时间、删除时间。

### 2.2 CI Token / Webhook Secret

1. 在 GitLab/Jenkins/GitHub 侧签发新 Token，权限最小化，设置有效期。
2. 更新 `ci_platforms`（通过 UI，不要直接改库——直接改库会绕过加密）。
3. Webhook Secret 同步更换，并确认回调验签仍通过。
4. 撤销旧 Token。

### 2.3 主机凭据

按 `last_used_at` 倒序处理（最近在用的优先）：

- **口令类**：改主机口令 → 在平台更新 → 用 Web 终端连一次确认 → 记录。
- **私钥类**：生成新密钥对 → `authorized_keys` 加新公钥 → 平台更新私钥 →
  连通确认 → **再**从 `authorized_keys` 移除旧公钥。
- 顺序反了会把自己关在门外。

### 2.4 平台自身的密钥（顺带一起做）

```bash
# 每个都要独立生成，不要复用同一个随机串
openssl rand -hex 32   # JWT_SECRET_KEY        —— 轮换后所有人需重新登录
openssl rand -hex 32   # AES_SECRET_KEY        —— 见下方警告
openssl rand -hex 32   # CREDENTIAL_MASTER_KEY —— 见下方警告
openssl rand -base64 24 | tr -d '\n'  # POSTGRES_PASSWORD
```

> **警告：`AES_SECRET_KEY` 和 `CREDENTIAL_MASTER_KEY` 不能直接换。**
> 库里的 AK/SK 与主机凭据是用它们加密的，直接换会导致**全部密文无法解密**。
> 必须走"旧密钥解密 → 新密钥加密"的重加密流程（`backups/…before_key_rotation…`
> 这个文件名说明 2026-07-06 做过一次，可以照当时的方式做）。
> 如果 §2.1–2.3 已经把所有凭据都换成新值了，那更简单：**换密钥 + 重新录入凭据**，
> 不需要重加密。
>
> `JWT_SECRET_KEY` 可以随时换，代价只是所有人重新登录一次。

---

## 3. 验证旧凭据已失效（不可跳过）

轮换的失败模式不是"忘了换"，而是"换了但旧的还能用"。逐条验证：

```bash
# 云 AK：用旧 AK 调一次只读接口，期望 401/403
# 阿里云示例（把 OLD_AK/OLD_SK 放进环境变量，不要写进命令历史）
aliyun ecs DescribeRegions --AccessKeyId "$OLD_AK" --AccessKeySecret "$OLD_SK" 2>&1 | tail -3
# 期望：InvalidAccessKeyId.NotFound 或 Forbidden

# CI Token：期望 401
curl -s -o /dev/null -w '%{http_code}\n' -H "PRIVATE-TOKEN: $OLD_TOKEN" https://<gitlab>/api/v4/user

# 主机口令/私钥：期望 Permission denied
ssh -o PreferredAuthentications=publickey -o IdentitiesOnly=yes -i /tmp/old_key user@host true
```

把每条命令的输出贴进变更单。**"我在控制台看到它是禁用的"不算验证**。

---

## 4. 检查异常调用

在旧凭据的有效期内（`e8b751b` 提交时间 → 旧凭据禁用时间）查：

- 云侧：ActionTrail / CloudTrail / 操作审计，按旧 AK 过滤，看有无非预期来源 IP、
  非预期地域、非预期动作（尤其 `CreateUser`、`AttachPolicy`、`CreateAccessKey`、
  `RunInstances`、`CreateSnapshot`）。
- CI 侧：Token 的最近使用记录、异常 pipeline 触发、被改动的 CI 配置。
- 主机侧：`/var/log/secure`、`/var/log/auth.log` 的成功登录，比对 `ops_login_logs`
  ——平台外的登录尤其可疑。
- 平台侧：`audit_logs`、`ops_command_logs`、`operation_logs`。

结论无论有无异常都要写下来，包括"查了哪些、时间范围、无异常"。

---

## 5. Git 历史清洗

**前置：§1–§4 全部完成并留档。**

```bash
# 0) 先做一份完整镜像备份，放在仓库之外
git clone --mirror git@github.com:wcy900522/OpsPilot.git /safe/place/OpsPilot-before-cleanup.git

# 1) 通知所有协作者停止 push，并说明清洗后需要重新克隆

# 2) 用 git-filter-repo（不要用 filter-branch，已废弃且容易漏）
pip install git-filter-repo
cd /tmp && git clone git@github.com:wcy900522/OpsPilot.git OpsPilot-clean && cd OpsPilot-clean
git filter-repo --invert-paths --path backups/ --path-glob '*.dump'

# 3) 确认 blob 已消失
git rev-list --all --objects | grep -i 'backups/\|\.dump' && echo "!! 仍有残留" || echo "OK: 已清除"
git cat-file -s c3a38c044e16a564b24f12946a11258b38fb8e50 2>/dev/null && echo "!! blob 仍可达" || echo "OK: blob 不可达"

# 4) 推送（会改写历史，不可逆）
git push --force --all
git push --force --tags
```

清洗后立即补上防复发：

```bash
# .gitignore 增加
backups/
*.dump
*.sql.gz
```

并考虑加 pre-commit 钩子拦截 `*.dump` / `*.pem` / `.env`。

---

## 6. 远端 / fork / cache 清理

force push **不会**让旧对象立刻从 GitHub 消失：

1. 在 GitHub 提 support ticket，要求对该仓库执行 GC 并清除 dangling objects
   （只有 GitHub 侧能做，自助 force push 做不到）。
2. 列出所有 fork（`/network/members`），逐个联系或申请删除——fork 保留独立对象库。
3. 检查 PR 引用：`https://github.com/wcy900522/OpsPilot/pull/<n>/commits/<sha>`
   在 GC 之前仍可访问已删除的 commit。
4. 检查第三方镜像与代码搜索：GitHub Code Search、grep.app、SourceGraph、
   Google Cache、以及任何 CI 制品仓库。
5. 若仓库是 public：在 §1 的评估结论里写明"必须假定台账已外泄"，
   并对 dump 里出现的公网 IP 单独收敛暴露面（安全组、跳板机、端口）。

---

## 7. 完成判定

全部为「是」才算关闭：

- [ ] 仓库可见性已确认并记录（public / private）
- [ ] `cloud_accounts` 每条都已换新 AK 并验证旧 AK 失效（附命令输出）
- [ ] `ci_platforms` 每条 Token 已换新并验证旧 Token 401
- [ ] Webhook Secret 已换新且回调验签通过
- [ ] `ops_host_credentials` 每条已换新并连通验证
- [ ] `JWT_SECRET_KEY` / `POSTGRES_PASSWORD` 已换新
- [ ] `AES_SECRET_KEY` / `CREDENTIAL_MASTER_KEY` 已换新，且密文可正常解密（或凭据已全部重录）
- [ ] 云侧 / CI 侧 / 主机侧 / 平台侧异常调用排查结论已归档
- [ ] `git rev-list --all --objects | grep -i 'backups/\|\.dump'` 无输出
- [ ] GitHub GC ticket 已提交并得到确认
- [ ] fork / PR 引用 / 第三方镜像已排查
- [ ] `.gitignore` 与 pre-commit 防复发已就位

---

## 附：本文档结论的复核脚本

任何人都可以重跑以下命令核对 §0 的判断，不需要相信本文档：

```bash
cd /work/my_cmdb/cloudcmdb
B=c3a38c044e16a564b24f12946a11258b38fb8e50

git cat-file -s $B                                    # 248054
git rev-list --all --objects | grep backups/          # blob 仍可达
git branch -r --contains e8b751b                      # origin/main -> 已推送
git cat-file -p $B | strings | grep -c '^COPY public\.'   # 60 张表

# 明文凭据探测（只输出计数，不输出值）
for p in LTAI AKID AKLT ASIA AKIA; do echo -n "$p: "; git cat-file -p $B | strings | grep -c "$p"; done
git cat-file -p $B | strings | grep -cE '\$2[aby]\$'  # bcrypt 哈希数

# 主密钥是否曾以字面量进入历史
git log --all --format=%h -S"CREDENTIAL_MASTER_KEY=" -- '*.yml' '*.yaml' '*.sh' '*.md' |
  while read c; do echo "--- $c"; git show $c | grep -E '^\+.*(SECRET_KEY|MASTER_KEY)=' | head -3; done
```
