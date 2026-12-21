# Phase 0 后续收尾与验证（2026-09-14）

基线：`audit-fixes @ 71ca470` 加当前未提交工作树。保留既有改动，未创建新服务、未运行生产迁移、未改写 Git 历史或轮换真实凭据。本报告记录代码验证，Phase 0 仍为 **No-Go / 未签署**。

## 当前已交付行为

| 项目 | 当前实现与本轮收尾 |
|---|---|
| R4 强制改密 | 复核管理员重置标记、受限登录、资料查询、本人改密、解除标记及吊销流程。HTTP 业务接口、刷新和 WebSocket 拒绝受限账号；前端提供改密页和路由拦截。`0004_user_must_change_password` 已存在，生产尚未迁移。 |
| R5 DNS 固定连接 | 通知、Monitoring、Log Center 共用 `PinnedExternalTransport`；TCP 连接使用已校验 IP，保留原 Host、端口和 TLS SNI/证书校验；禁用环境代理与自动重定向，拒绝跨来源请求。本轮补非全局地址拦截，覆盖 `100.64.0.0/10` 及其 IPv4-mapped IPv6。 |
| 权限扫描 | 修正旧测试未识别强制改密认证依赖的问题；仅允许本人改密两条兼容路径与注销使用该依赖，业务写接口使用它会导致测试失败。三条入口补匿名请求 401 验证。 |
| 真实 Redis 测试隔离 | 强制改密测试改用 fixture 配置的撤销键命名空间，避免在真实 Redis 写入未隔离的 `auth:epoch` 键。 |
| Dashboard 缓存 | 复核既有五种全局聚合缓存；增加缓存响应模型校验，损坏/旧格式重建，缓存版本升至 v2；补 TTL、故障、数据库错误、来源隔离、并发和鉴权回归。 |
| 请求关联 | 已有 request-id 中间件覆盖异常及 CORS；本轮将服务器生成的 ID 加入审计 `request_params.request_id`，与响应头/日志关联，无需新增列。 |
| 配置说明 | 补 `.env.example`、`backend/.env.example` 和 Compose 中的 `DASHBOARD_CACHE_TTL_SECONDS`；修正关闭审计配置的过期描述。 |

## 验证证据

既有测试服务：PostgreSQL 16，`opspilot-phase0-pg-20260908`，`127.0.0.1:55432/opspilot_phase0_test`；Redis 7，`opspilot-phase0-redis-20260908`，`127.0.0.1:56379/15`。仅读取专用容器连接配置，未读取应用 `.env` 凭据，未新建环境。

在 `backend/` 执行，连接 URL 由测试环境提供：

```sh
APP_ENV=test AUTH_SECURITY_FAIL_OPEN=false JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60 \
  .venv/bin/python -m pytest tests/ -q \
  --junitxml=../docs/security/phase-0/evidence/opspilot-continuation-postgres-20260914.xml
```

- 完整测试进程：**681 passed，0 skipped，11 warnings，277.95 秒**。证据：[JUnit](evidence/opspilot-continuation-postgres-20260914.xml)。此前跳过的 PostgreSQL 并发审批行锁和真实 Redis 重连用例均已执行通过。
- 该进程设置了 `TEST_DATABASE_URL` / `TEST_REDIS_URL`；共享 fixture 使用 PostgreSQL/Redis。部分旧测试自行建立 SQLite，迁移脚本测试使用临时 SQLite。因此 **681 项通过不代表 681 项均使用 PostgreSQL**，P1-07 不据此关闭。
- 新缓存/审计/安全收尾针对性验证：**50 passed，16.68 秒**。证据：[JUnit](evidence/opspilot-continuation-targeted-20260914.xml)。之后补充的三条匿名鉴权测试已包含在 681 项完整回归中。
- 修复前全量基线：659 passed、1 failed、2 skipped；失败为权限扫描未识别强制改密依赖，修复后的完整回归已通过。保留 [失败基线](evidence/opspilot-continuation-baseline-20260914.xml) 便于追溯。
- `frontend/npm run build`：通过，2543 modules，31.06 秒；现有 Rollup PURE 注释警告保留。此构建不代表前端体积优化已经完成。
- `git diff --check`、Python 编译检查通过；`alembic heads` 只读检查返回 `0004_user_must_change_password`。
- 沙箱内 TestClient 运行无输出后中断；后续回归经批准在沙箱外完成。

### S2 自动化安全专项回归（调度 claim 修复前基线）

本轮复核任务书 S2 后，针对对象授权、审批期复核与快照、脚本风险、调度权限执行专项回归：**78 passed、1 skipped，1.98 秒**。证据：[JUnit](evidence/opspilot-s2-automation-regression-20260914.xml)。跳过项是并发审批行锁测试；该测试要求 PostgreSQL，本次隔离 SQLite 运行不将其计为通过。用例覆盖空/无效 scope、枚举及标签目标整单拒绝越权资源、审批期间授权/脚本/目标变化、拒绝审批不执行、无创建者的调度不借用管理员身份。此结果不替代真实目标 SSH 执行与 staging 发布验收。

### S2 调度重复派发修复（追加）

复核发现调度器在循环内逐条 `commit()` 会提前释放同一批次其余到期行的锁；另一个 worker 可能重新领取仍带旧 `next_run_at` 的行，导致重复远程执行。本轮改为先在一个事务内认领整批到期任务（同时推进下一次执行时间），提交后再逐项派发。没有创建者的遗留 schedule 现在会禁用并清空 `next_run_at`；cron 已损坏的 schedule 也会禁用，避免每个周期重复失败。隔离回归 **79 passed、2 skipped，2.04 秒**：[JUnit](evidence/opspilot-s2-scheduler-claim-20260914.xml)。两个跳过项均需要 PostgreSQL 行锁；当前没有配置 `TEST_DATABASE_URL`，因此批量领取的并发竞争断言尚未在 PostgreSQL 执行。SQLite 验证了 ownerless/损坏 cron schedule 禁用及后续不再被领取。真实 SSH 目标执行仍待 staging。

### S2 执行历史与日志对象读取授权（追加）

`GET /automation/executions` 和 `GET /automation/executions/{id}/logs` 此前只校验 `automation_execution:view`，可使普通查看者读取其他用户的目标、参数及命令输出。本轮改为普通用户仅可读取 `triggered_by` 为本人的执行；管理员保留全量排障视图。对不属于当前用户的执行 ID 按不存在返回 404，不暴露记录是否存在。执行授权、审批、风险、调度与该 API 回归在 `APP_ENV=test`、SQLite/FakeRedis 下 **81 passed、2 skipped、10 条既有 Pydantic 警告，9.42 秒**：[JUnit](evidence/opspilot-s2-execution-visibility-20260914.xml)。沙箱内 TestClient 再次停滞，后续经批准在沙箱外完成；两个跳过项都要求 PostgreSQL 行锁。未访问远程主机。

## 浏览器流程验证

使用 Playwright CLI、现有 `http://127.0.0.1/` nginx 入口和本轮构建产物。独立浏览器会话拦截全部 `/api/**`
为合成响应，未修改真实账号。合成 API 脚本最初因运行器无 `URL` 全局而失败；改用字符串路径解析后重新执行通过。

| 检查 | 结果 |
|---|---|
| 合成临时密码登录 | 跳转 `/change-password` |
| 受限账号直接打开 `/dashboard` | 重新跳回 `/change-password` |
| 确认密码不一致 | 显示校验错误，保留在改密页 |
| 正确改密提交 | 请求携带预期旧/新密码，成功后跳转 `/login` |
| 会话清理 | 成功后 sessionStorage 中 token/user 均已清除 |
| 390×844 视口 | 无横向溢出，表单与按钮可见 |

截图：[桌面改密](../../../output/playwright/phase0-followup-20260914/change-password-desktop.png)、
[移动端改密](../../../output/playwright/phase0-followup-20260914/change-password-mobile.png)、
[改密后登录](../../../output/playwright/phase0-followup-20260914/relogin-mobile.png)。本轮浏览器会话验证后关闭。
这些检查验证真实前端行为；真实后端认证由上述 PG/Redis 测试验证。HTTPS 与无凭据 WSS 握手已在
2026-09-16 验收，真实授权 SSH/Kubernetes WebSocket 会话仍待验收。

## 缓存与请求关联的运行边界

- `DASHBOARD_CACHE_TTL_SECONDS` 默认 30，范围 0～300，0 关闭；结果可能滞后一个 TTL。只缓存 `summary`、`operations-summary`、`cloud`、`types`、`regions`；权限相关事件、治理、趋势及成本不使用该共享缓存。
- API 先鉴权再读取缓存；缓存键按源数据库区分。Redis 故障时读取数据库，数据库错误原样传播且不入缓存。权限认证的 Redis 故障策略仍为 fail closed。
- 12 个同进程并发冷请求验证只计算一次；这是受控并发回归，不是生产容量压测。锁仅在当前进程内合并请求，多 worker 冷启动仍可各算一次；未宣称 P1-11 的并发压测已完成。
- request-id 每次请求重新生成，客户端头不可覆盖；审计中使用独立顶层元数据，不会被请求正文的同名字段覆盖。路由日志使用模板，避免记录 URL 中的具体标识或查询参数。
- Prometheus/OpenTelemetry、依赖级指标、跨 worker 调度互斥仍未接入。已有请求日志和缓存不得记为整个平台可观测性或多副本任务治理已完成。

## 部署前仍需完成

1. 凭据轮换、旧凭据失效、云/CI 调查和远端历史清理的真实证据。
2. 真实授权 WSS、SSH/Kubernetes 联调、证书续期告警及外部 TLS 扫描。
3. Schema Diff 和 DBA 审阅后部署 `0004` 所需字段；缺少该列时不能直接发布引用新模型的代码。生产迁移没有在本轮执行。
4. 现有管理员配置满足密码策略，完成回滚演练与四方签署。

后续性能、调度拆分、全套 PostgreSQL 转换及产品能力仍在[剩余清单](../../audit/OpsPilot-Remaining-Fixes-2026-09-11.md)中独立跟踪，不将其写成本轮已完成。

## 后续任务前移：N-4 敏感 Pod 日志读取审计

遵照用户“继续完成后续全部任务”的指示，前移修复审计清单中的 N-4 子项：敏感 GET 路径现在匹配 Pod 的 `/logs`、`/logs/stream`、`/logs/download`。三条路径通过实际 `OperationLogMiddleware` 的 ASGI 请求测试，结果 **3 passed**，证据：[JUnit](evidence/opspilot-audit-n4-focused-20260914.xml)。未连接 Kubernetes 集群。该修复不代表 Phase 9 全部完成；P1-05 before/after、request metrics、trace、采集和告警仍待后续任务。

## S4 后续修复：登录爆破阈值告警事件

`register_login_failure()` 现在在账号或客户端 IP 计数首次到达阈值时，各发出一条 `security.alert` 结构化告警日志；后续失败不重复发同一阈值事件。事件包含 scope、计数与窗口，不包含原始账号或 IP。整份认证加固测试 **26 passed**，证据：[JUnit](evidence/opspilot-auth-alert-targeted-20260914.xml)。这验证事件发出，不代表生产日志采集/通知通道已接线；运维侧仍需配置并演练告警接收。

补充的认证与 Phase 0 综合回归在产生 pytest 总结前停滞并被中断，不计入通过项；隔离的认证加固文件已完整通过。

## S3 后续修复：RBAC 写请求严格校验

`/roles/` 创建、角色更新、批量设置角色权限和 `/permissions/` 创建现在使用 `extra="forbid"` 的 Pydantic 请求模型。角色更新不能携带 `code`/`is_builtin`，权限 ID 必须为 JSON 整数，未声明字段及越界长度在进入服务层前被拒绝。六条新增 HTTP 用例加一条既有匿名 `POST /roles/` 的 401 基线测试通过：**7 passed**（10 条既有 Pydantic deprecation warnings），证据：[JUnit](evidence/opspilot-rbac-request-schemas-20260914.xml)。沙箱中的 TestClient 请求挂起（同一既有匿名基线也挂起）；经批准在沙箱外使用测试 SQLite/FakeRedis 完成此组验证。生产发布边界仍待解决：`must_change_password` 及迁移 `0004` 相对 Phase 0“不新增列”裁决的调整尚未登记，不能据本次请求校验测试宣告 S3 完整验收。

管理员重置现改为后端生成 24 字节临时密码，不接受管理员指定的密码；响应 `Cache-Control: no-store, private`，旧会话吊销后置入 `must_change_password` 限制。用户管理界面使用独立的“生成一次性临时密码”操作，并通过一次性弹窗展示/复制；创建用户的初始密码流程保持原状。服务层/策略用例 **4 passed**：[JUnit](evidence/opspilot-s3-generated-temp-password-unit-20260914.xml)；真实 HTTP 重置/拒绝指定密码 **2 passed**：[HTTP JUnit](evidence/opspilot-admin-temp-password-20260914.xml)。`frontend/npm run build` 通过（2543 modules）；全量浏览器管理员重置流程尚未单独执行。

2026-09-14 追加尝试在构建产物上执行该浏览器流程：当前 nginx 入口未运行，临时 Vite preview 在沙箱内因 loopback 监听权限失败；获准启动后，Playwright CLI 浏览器能打开页面，但会话守护进程未能跨 CLI 调用保持，因此未能完成合成 API 交互。临时 preview 已停止；未连接后端、使用真实账号或写入业务数据。S3 浏览器验收仍需在可持续运行的本地入口或 staging 环境补做。迁移 `0004` 仍未部署，S3 的发布边界裁决仍开放。

## P1-05 后续修复：权限管理关键变更差异审计

统一操作审计中间件现会在请求成功提交后，写入端点提供的 allowlist
`changes` 快照，并在写入前再次递归脱敏及对完整参数执行 8KB 上限。
用户创建、资料/状态/角色变更、删除及管理员重置密码；角色创建、更新、
删除和权限分配；资源授权的授予、撤销和批量授予均已提供 `before/after`
快照。密码重置只记录“密码已轮换”和强制改密状态，不记录临时密码、密码
哈希或任何凭据。

专项回归 **39 passed、10 条既有 Pydantic 警告、9.94 秒**，证据：
[JUnit](evidence/opspilot-p1-05-audit-change-20260914.xml)。其中包含真实
`POST /api/roles/` 路由经过 `OperationLogMiddleware` 后写入审计队列的
断言，以及中间件脱敏断言；运行使用测试 SQLite/FakeRedis，未访问生产审计表。
该实现关闭权限管理域的 before/after 缺口，但云账号、自动化、Kubernetes、
发布等其余写域尚未逐端点提供快照，故 P1-05 仍为部分完成，不能以此替代完整
跨域审计验收。

### P1-05 追加：云账号凭据域

云账号创建、更新、删除及连接测试现记录提交后的 allowlist 差异快照。快照只含
账号名称、云类型、状态、备注、非敏感 provider 配置和“凭据已配置”布尔值，绝不
包含 AccessKey、Secret 或其加密密文。专项 **2 passed、3.63 秒**：[JUnit](evidence/opspilot-p1-05-cloud-account-audit-20260914.xml)。
自动化、Kubernetes、发布等写域仍待覆盖。

### P1-05 追加：自动化脚本域

自动化脚本的创建、编辑与删除现在写入提交后的 before/after 快照。为避免命令
正文携带 token、凭据或内部 URL，快照只保存名称、类型、版本、风险、状态、标签、
内容长度和 SHA-256 指纹。专项 **2 passed、10 条既有 Pydantic 警告、8.25 秒**：
[JUnit](evidence/opspilot-p1-05-automation-script-audit-20260914.xml)。作业、
调度、执行审批与 Kubernetes/发布域仍待覆盖。

### P1-05 追加：自动化作业与调度

作业和调度的创建、编辑、删除已接入 before/after 审计。作业快照记录策略、超时、
重试、审批开关和关联对象；目标范围与参数仅记录 SHA-256 指纹。调度快照记录
cron、时区、启停及运行时间。专项 **6 passed、1.61 秒**：
[JUnit](evidence/opspilot-p1-05-automation-job-schedule-audit-20260914.xml)。
执行审批与 Kubernetes/发布域仍待覆盖。

### P1-05 追加：自动化执行与审批

脚本/作业执行和审批现记录执行状态差异。快照只保留执行标识、状态、审批状态、
执行策略、关联对象、目标数量及 scope/参数/目标的 SHA-256 指纹；不记录目标 IP、
参数正文、命令输出或审批备注。专项 **19 passed、2 skipped、1.54 秒**：
[JUnit](evidence/opspilot-p1-05-automation-execution-audit-20260914.xml)。跳过的
既有用例要求 PostgreSQL 行锁。Kubernetes 与发布域仍待覆盖。

### P1-05 追加：Kubernetes 访问授权

Kubernetes 集群/Namespace 访问授权的创建与删除现记录提交后的 allowlist
`before/after` 快照。快照仅含授权 ID、集群、Namespace、用户或角色主体、启停、
有效期和创建人；不记录可任意填写的备注，避免工单内容或误填的凭据进入操作审计。
专项回归 **48 passed、4.38 秒**：[JUnit](evidence/opspilot-p1-05-k8s-access-audit-20260914.xml)。
测试使用临时 SQLite/FakeRedis，未连接 Kubernetes 集群。Kubernetes 资源清单、Helm、
ArgoCD 及发布写域仍待逐端点覆盖，P1-05 仍为部分完成。

### P1-05 追加：ArgoCD Server 配置

ArgoCD Server 的创建、更新、停用和成功连接测试也已接入提交后的
allowlist `before/after` 快照。快照包含名称、地址、TLS 校验、是否配置自定义 CA、
关联集群、状态、版本、测试时间及启停状态；不含 token、token 指纹或 CA 证书正文。
Kubernetes 授权、ArgoCD 服务及审计快照联合回归 **56 passed、4.80 秒**：
[JUnit](evidence/opspilot-p1-05-k8s-argocd-audit-20260914.xml)。测试只使用临时
SQLite/FakeRedis，未连接 Kubernetes 或 ArgoCD。Kubernetes 资源清单、Helm 和发布
写域仍待覆盖。

### P1-05 追加：Helm 生命周期操作

Helm 安装、升级、回滚和卸载在成功结束后，现将已有受控操作记录的 allowlist
摘要关联到统一操作审计。摘要含目标集群、Namespace、Release、动作、Chart/版本、
请求 revision、状态、dry-run、values 的 SHA-256 指纹和时长；不含 values 正文、
命令文本、runner 错误或 kubeconfig。Kubernetes 授权、ArgoCD、Helm 服务及审计快照
联合回归 **70 passed、5.67 秒**：[JUnit](evidence/opspilot-p1-05-k8s-write-audit-20260914.xml)。
测试只使用临时 SQLite/FakeRedis，未连接 Kubernetes、Helm 或 ArgoCD。Kubernetes
资源清单、ArgoCD 应用操作和发布写域仍待覆盖。

### P1-05 追加：Kubernetes 通用资源操作

通用资源的创建、修改、删除、扩缩容与滚动重启现记录提交后的差异审计。因 Kubernetes
返回的标签、注解、状态及 Secret/ConfigMap 内容均是任意结构，快照只保留集群、资源
类型、Namespace、名称、动作、dry-run、resourceVersion、删除选项和副本数；创建/
修改的 manifest 或 patch 仅保留 SHA-256 指纹，不复制正文或 API 响应。Kubernetes
网关、授权、Helm、ArgoCD 与审计快照联合回归 **96 passed、5.95 秒**：
[JUnit](evidence/opspilot-p1-05-k8s-resource-audit-20260914.xml)。网关测试使用
MockTransport，未连接真实 Kubernetes、Helm 或 ArgoCD。ArgoCD 应用操作和发布写域
仍待覆盖。

### P1-05 追加：ArgoCD 应用与应用发布

ArgoCD 应用刷新、同步与回滚现在将受控操作记录的最小摘要关联到统一审计：仅保留
操作/Server/集群/应用标识、动作、状态、dry-run 与时长，不复制仓库地址、请求摘要、
应用结果或错误文本。应用发布记录的创建、状态更新与回滚请求也已接入 before/after；
回滚会记录源发布的 `rollback_status` 变化及新建的回滚记录。发布备注、回滚原因与
自由结构 `config` 均不入审计。发布、Kubernetes、ArgoCD、Helm 与审计联合回归
初始联合回归为 **121 passed、10.78 秒**；下节加入导出任务后，已由 **134 passed** 的
同日联合证据取代。全部测试使用临时 SQLite/FakeRedis 和 MockTransport，不连接真实
基础设施。关键写域已补齐代码级快照，但 P1-05 仍需完成其余写路由清单复核及部署环境
验证，不能据此签署跨域审计验收。

### P1-05 追加：Kubernetes 资源导出任务

Kubernetes 资源 CSV 导出任务的创建、取消与重试已接入差异审计。快照只保留任务编号、
目标集群/资源/Namespace、重试关系、状态、计数、创建/取消人及生命周期时间；关键词、
标签/字段选择器、服务器文件名、错误文本与导出内容均不记录。跨域联合回归更新为
**134 passed、14.87 秒**：[JUnit](evidence/opspilot-p1-05-cross-domain-audit-20260915.xml)。
测试仍仅使用临时 SQLite/FakeRedis 和 MockTransport，未连接真实基础设施。

## P2-06 后续修复：系统数据字典请求校验

审计复查发现已挂载的数据字典创建/更新接口仍接受裸 `dict`，未声明字段会绕过
OpenAPI/Pydantic 校验，且更新请求遗漏 `value`、`sort`、`description` 或 `enabled` 时会
意外覆写默认值。现已替换为 `DictionaryCreate` / `DictionaryUpdate` 严格模型：拒绝未
声明字段、限制长度、拒绝空名称/键，并只更新明确提交的字段。数据字典的创建、更新、
删除还接入 allowlist 审计快照；自由文本 value/description 不写入审计。系统字典及
既有跨域审计联合回归 **138 passed、10.62 秒**：
[JUnit](evidence/opspilot-p1-05-and-p2-06-audit-20260915.xml)。

## P2-08 后续修复：资源筛选表达式索引

资源筛选必须继续兼容历史数据中的云厂商/资源类型大小写差异，不能贸然改成等值比较。模型和
新增 `0005_resource_filter_expression_indexes` 迁移为 `lower(cloud_type)`、
`upper(resource_type)` 创建表达式索引，使既有筛选谓词可利用索引而不重写库存。SQLite 回归
**2 passed、23 deselected、16.72 秒**，证据：
[JUnit](evidence/opspilot-p2-08-expression-indexes-20260915.xml)。尚未对 PostgreSQL 执行
迁移或采集 `EXPLAIN` 基线，故不能作为生产性能验收。

### P0-04 追加：现网 Schema Baseline 验收

2026-09-16 已对现网 `cloudcmdb` 创建权限为 600 的完整备份，并复制结构到独立演练库。演练库从
旧 revision 标记为新基线后成功升级至 `0005_resource_filter_idx`；四张会受数据转换影响的审计表
均为 0 行。现网随后按同一路径升级成功。最终与空基线对比为 **0 缺失列、0 类型差异、0 非空差异**，
仅保留两个已知无害遗留列。P0-04 已关闭。

## P2-17 历史修复：空轮换失败关闭

`CredentialEncryptionService.rotate_key()` 原先静默返回空映射，可能让调用方误认为已完成轮换。
当时该接口改为明确抛出 `NotImplementedError`，避免虚假成功。此后已由本文末尾的“SSH 凭据事务化
轮换”实现替代；该历史记录保留原始测试证据，不能作为当前行为说明或实际轮换验收。

## P2-19 后续修复：CI 平台 URL SSRF 防护

CI 平台创建和更新 `base_url` 均接入现有 URL 守卫，拒绝非 HTTP(S)、内嵌凭据、内网、回环、
链路本地、保留地址和元数据服务，并在连接时使用已校验地址以抵御 DNS 重绑定。创建/更新入口
回归 **1 passed、35 deselected、1.25 秒**，证据：
[JUnit](evidence/opspilot-p2-19-ci-url-guard-20260915.xml)。Kubernetes API 常位于私网，
不能直接复用公网拒绝策略；其受控 CIDR/名称白名单设计及真实网络验证仍待完成。

## P1-17 后续修复：外部读取依赖容错

监控中心和日志中心的已固定 DNS 外部读取请求现通过统一韧性入口执行：仅 GET/HEAD/
OPTIONS 在 transport 错误或 5xx 时最多尝试三次，延迟为 100ms、200ms；外部 POST 默认
不重试，避免重复提交通知或写操作。连续三次最终失败会打开当前进程的 30 秒熔断器，
后续调用返回受控 `503 external_circuit_open`；4xx 代表依赖可达，不计入熔断。监控与日志
Provider 连接测试保留该 503，而不是错误包装为 502。专项 **20 passed、10 条既有 Pydantic
警告、10.13 秒**：[JUnit](evidence/opspilot-p1-17-external-resilience-20260915.xml)。
测试只使用模拟传输。熔断状态尚未跨 API 副本共享，Provider 完整重试/降级策略、优雅
停机和生产故障演练仍属 Phase 4，不能据此关闭 P1-17。

### P1-17 追加：云资源采集瞬态失败重试

云资源同步现在在任何区域目录或资源写入前，完整读取一次 Provider 的区域和资源快照。
仅 `TimeoutError`、连接/系统网络错误和 HTTP transport 错误会按 250ms、500ms 延迟最多
尝试三次；认证、授权与 Provider 业务响应错误不重试，以免掩盖配置错误。成功读取后才写入
区域目录及资源，因此重试不会重复 upsert 或改变失败尝试期间的本地 inventory。

窄范围回归 **2 passed、22 deselected、17.47 秒**，证据：
[JUnit](evidence/opspilot-p1-17-cloud-sync-retry-20260915.xml)。覆盖既有不完整资源类型不误标
missing，以及两次超时后第三次成功、只在成功后持久化的路径。测试使用临时 SQLite 和模拟
Provider，不覆盖厂商 SDK 的限流异常类型、跨进程熔断、断点续传或生产故障演练。

### P1-17 追加：Kubernetes API 安全读取重试

Kubernetes Gateway 的 GET/HEAD/OPTIONS 现在在 HTTP 5xx 或 transport 异常时异步重试，
最多三次，延迟 200ms、400ms。4xx 立即按既有错误语义返回；POST/PATCH/PUT/DELETE 只执行
一次，避免因网络不确定性重复创建、修改或删除资源。最终 timeout、连接异常和其他 transport
异常分别返回受控 504/502，不再泄露原始异常。未引入全局/跨副本 Kubernetes 熔断器。

Gateway 与既有外部依赖专项 **46 passed、10 条既有 Pydantic 警告、10.30 秒**，证据：
[JUnit](evidence/opspilot-p1-17-kubernetes-read-retry-20260915.xml)。使用 MockTransport
覆盖两次 503 后读取成功、写请求不重试和既有网关行为；未访问真实 API Server 或演练集群
控制面故障。

Kubernetes 的安全读取还按 cluster API 地址维护进程内熔断状态：连续三次最终的 5xx 或
transport 失败后打开 30 秒，期间返回 `503 k8s_circuit_open` 而不再建立连接；任一可达的
响应会清除该 cluster 的状态。各 cluster 相互隔离，资源写操作不读取、写入或触发该熔断器。
更新后的 Gateway 专项 **47 passed、10 条既有 Pydantic 警告、10.08 秒**，证据：
[JUnit](evidence/opspilot-p1-17-kubernetes-circuit-20260915.xml)。仍不提供跨 API worker
共享状态、半开探测协调或真实集群故障演练。

## N-7 后续修复：启动失败与健康探针语义

应用 lifespan 的数据库初始化失败现会中止启动，调度器不会在未知 schema
状态下启动。`/api/health/live` 为不访问依赖的进程存活探针；
`/api/health/ready` 为数据库就绪探针，数据库不可用时返回 `503`、
`status=unready` 与 `Retry-After: 5`，且不暴露连接错误。原
`/api/health` 保持为就绪探针兼容入口。容器 Docker HEALTHCHECK 与部署
指南已指向 `/ready`；Kubernetes 示例将 liveness 指向 `/live`。

运行时专项 **5 passed、10 条既有 Pydantic 警告、10.48 秒**，证据：
[JUnit](evidence/opspilot-n7-runtime-health-20260914.xml)。覆盖数据库成功、
不可用、活性不探测依赖，以及 bootstrap 失败时拒绝启动；没有启动或修改任何
真实服务。完整优雅退出、依赖退避/熔断及多副本运行时治理仍在 Phase 4 开放。

## N-6 后续修复：FinOps 调度责任主体

每日 FinOps 调度不再按 ID 选取任意管理员。仅当
`FINOPS_SCHEDULER_ACTOR_ID` 显式指向一个启用的 admin（建议专用服务账号）
时才入队；缺失、无效、停用或非 admin 配置都会安全跳过并记录原因。入队
payload 标记 `execution_source=scheduler` 及配置 actor ID，业务审计继续关联该
明确的 actor，避免归因给无关管理员。环境样例、Compose 与部署指南已增加配置
说明。

专项 **8 passed、10.48 秒**，证据：
[JUnit](evidence/opspilot-n6-scheduler-identity-20260914.xml)。覆盖未配置、
无效/停用/非 admin actor 以及有效 actor；同时运行既有自动化调度用例。该项
只修复 FinOps 的静默管理员选择，不提供全平台机器账号、scope 或多副本调度
治理，后者仍属 Phase 10/12。

## P1-18 后续修复：结构化请求日志与基础指标

平台根日志处理器现统一输出紧凑 JSON：固定包含 UTC `timestamp`、`level`、
`service`、`logger`、`message` 和 `request_id`；请求完成事件额外包含
`event=http_request`、`method`、路由模板 `path`、`status_code` 与
`latency_ms`。中间件只使用 Starlette 路由模板或固定 `<unmatched>`，不把原始 URL、
查询串、request-id、用户或请求体作为 Prometheus 标签。未捕获异常日志只保留异常类型，
不再把可能含调用方/Provider 数据的异常文本写入日志。

新增后端私网抓取端点 `GET /metrics`，输出进程内 HTTP 请求计数和延迟直方图的
Prometheus 0.0.4 文本格式，标签仅为 method、路由模板和状态码。浏览器反向代理明确
返回 404；采集器必须从受控内网访问 backend 服务。计数和直方图为单进程内存数据，
重启会清零，不能跨 worker 聚合，也没有替代 OpenTelemetry、依赖链路、日志采集、告警
规则或生产采集验证。

专项 **22 passed、10 条既有 Pydantic 警告、9.84 秒**，证据：
[JUnit](evidence/opspilot-p1-18-structured-logging-20260915.xml)。覆盖 JSON 请求事件、
不记录私有路径、Prometheus 标签边界和 `/metrics` 路由；只使用 in-process ASGI、
临时 SQLite/FakeRedis，不连接监控系统或生产环境。

认证成功后，认证依赖会把数值 `user_id` 放入本次请求状态；请求完成 JSON 日志的 allowlist
据此包含该字段，未认证请求则省略。日志不写 username、Authorization、token、cookie、密码或
请求体。认证/日志专项 **60 passed、10 条既有 Pydantic 警告、11.29 秒**，证据：
[JUnit](evidence/opspilot-p1-18-authenticated-log-20260915.xml)。这仍不是跨服务 trace、
集中采集或生产告警验收。

受控错误也会在请求完成事件写入稳定的 `error_code`：业务异常使用其既有业务码，参数校验、
HTTP 和未捕获异常分别为 `validation_error`、`http_error` 和 `internal_error`。异常文本、
请求体和 Provider 原始错误仍不进入日志。日志/认证回归 **60 passed、10 条既有 Pydantic
警告、11.16 秒**，证据：[JUnit](evidence/opspilot-p1-18-error-code-20260915.xml)。

## P1-03 后续修复：调度器从 API 进程分离

Compose 新增单实例 `scheduler` 服务，运行 `python -m scripts.run_scheduler`；API 服务固定
`SCHEDULER_ENABLED=false`，使 HTTP API 后续可以增加 worker/副本而不在每个进程启动
APScheduler。scheduler 仅在 API 健康检查成功后启动，并使用相同的 JSON 日志格式。它捕获
`SIGTERM`/`SIGINT` 后停止接受调度并调用既有 `shutdown_scheduler()`。

API 是唯一执行 Alembic 与默认数据初始化的迁移门；scheduler 设置
`RUN_MIGRATIONS=false`，避免两个容器并发修改 schema。`entrypoint.sh` 对该开关只接受
true/false 等明确值，非法值会拒绝启动。该安排没有运行 Compose、迁移或部署任何真实服务。

联合专项 **30 passed、10 条既有 Pydantic 警告、9.20 秒**，证据：
[JUnit](evidence/opspilot-p1-03-and-p1-18-20260915.xml)。覆盖独立 scheduler 生命周期、
API 健康语义及 P1-18 日志/metrics 路径；另以 YAML 解析检查服务命令和 API/scheduler
开关。没有执行多副本/多 scheduler 竞争、真实远程任务、容器启停或 Kubernetes 编排验收。

## P1-02 后续修复：API 多 worker 启动入口

后端镜像入口改为 `python -m scripts.run_api`。它只启动 Uvicorn HTTP worker，
数量来自限制为 1～16 的 `WEB_CONCURRENCY`（Compose 默认 2）；不导入或启动 scheduler。
结合前节 API 的 `SCHEDULER_ENABLED=false`，多 worker 不会重复注册 APScheduler 任务。
部署时必须按 CPU、数据库连接池、Redis 和外部 Provider 限额调整该值，不能将默认值视为
容量结论。

与调度和可观测性联合专项 **31 passed、10 条既有 Pydantic 警告、9.14 秒**，证据：
[JUnit](evidence/opspilot-p1-02-p1-03-p1-18-20260915.xml)。覆盖 API 启动命令、scheduler
生命周期、健康端点、JSON 请求日志和 metrics；仅做脚本/YAML/进程内验证，未构建镜像、
未启动两 worker 容器、未做压力/连接池容量测试或生产扩容。

## P1-01 后续修复：纯同步数据库路由移出事件循环

对 API 源码 AST 复核后，将 21 个既有 `async def`、但没有 `await` 且直接调用同步
SQLAlchemy Session 的 HTTP 路由改为普通 `def`。范围包括用户管理、Kubernetes
授权/ArgoCD 操作与审计列表、Helm/导出记录，以及旧 Kubernetes 管理兼容写入口。FastAPI
会把这些普通路由置于线程池执行，避免单次同步数据库调用阻塞某个 Uvicorn worker 的事件循环。

新增 AST 回归门：任何带路由装饰器、无 `await` 的 async 函数若直接调用同步 `db/session`
方法，测试立即失败。含 `await` 的 WebSocket、外部 Provider 和混合同步数据库路径没有被伪装成
已异步化，仍需服务层拆分或 AsyncSession 迁移；这不是全量异步数据库改造。

专项 **82 passed、10 条既有 Pydantic 警告、15.49 秒**，证据：
[JUnit](evidence/opspilot-p1-01-sync-api-routes-20260915.xml)。覆盖用户/RBAC、Kubernetes
授权/ArgoCD/导出及 AST 门；只使用测试 SQLite/FakeRedis 和模拟传输，未做真实并发负载、
PostgreSQL 慢查询或外部 Kubernetes 调用。

## P1-10 后续修复：监控对象列表 N+1 收敛

Monitoring 的应用对象列表不再为页面中每个应用单独查询环境数量，改为按当前页面
application ID 的单条 `GROUP BY` 聚合。Kubernetes 对象列表也不再为每个集群分别查询
namespace/deployment/service/ingress 数量，改为四类对象各一条按 cluster ID 分组的查询。
空页不执行无意义的统计查询；响应字段和零计数语义不变。

专项 **24 passed、10 条既有 Pydantic 警告、11.60 秒**，证据：
[JUnit](evidence/opspilot-p1-10-monitoring-n-plus-one-20260915.xml)。新回归以 SQLAlchemy
语句监听验证三个应用的环境统计始终只执行“总数、页面、分组统计”三条查询。其他服务的
循环查询、关系预加载、真实 PostgreSQL `EXPLAIN` 和容量压测仍未完成。

### P1-10 追加：FinOps 对账批量聚合

FinOps 账单对账原来会对每个云账号分别查询产品行数、产品金额、资源金额及最新快照。
现改为固定四次查询：账号列表、产品账单 `GROUP BY account_id`、资源账单
`GROUP BY account_id`、按账号/ID 倒序读取快照并在内存选择最新记录。对账状态、金额精度、
空账单和最新快照语义保持不变，账号数不再放大 SQL 往返次数。

FinOps 与监控查询专项 **25 passed、7.32 秒**，证据：
[JUnit](evidence/opspilot-p1-10-batched-reconciliation-20260915.xml)。新增两账号回归用
SQLAlchemy 监听确认对账固定四条 SQL；测试使用 SQLite，不替代 PostgreSQL 执行计划或并发
容量验证。

### P1-10 追加：平台健康云同步状态批量读取

平台健康检查原来会为每个云账号查询一次最新同步任务。现在按账号集合一次读取候选任务，
按 `account_id/start_time/id` 的既有排序在内存保留首条，因此最近任务、失败和过期判断语义不变，
账号数不再增加 SQL 往返。健康/查询回归 **6 passed、10 条既有 Pydantic 警告、7.32 秒**，证据：
[JUnit](evidence/opspilot-p1-10-cloud-health-batch-20260915.xml)。该验证使用 SQLite；
PostgreSQL 执行计划、其他循环查询与容量测试仍未完成。

### P1-10 追加：云成本同步产品行预加载

云成本同步会先读取当前账期、目标账号的全部既有产品成本行，并按 `(account_id, product_name)`
索引。供应商返回多个产品时，更新和新增逻辑通过该索引完成，不再为每个产品单独查询。三个
产品/账号组合的回归 **3 passed、3.40 秒**，证据：
[JUnit](evidence/opspilot-p1-10-cloud-cost-batch-20260915.xml)。测试断言成本同步只执行账号和
既有成本行两条 `SELECT`；写入语句数量因数据库方言而异。未覆盖 Provider 实际账单调用或
PostgreSQL 负载验证。

### P1-10 追加：云 Provider 列表聚合统计

云 Provider 列表原来会为每个支持的云厂商分别统计账号、活跃资源和启用区域。现在分别以
provider 分组三次聚合，连同配置表总计固定四条读取查询；新增云厂商不会增加 SQL 往返。四项
回归 **4 passed、8.94 秒**，证据：
[JUnit](evidence/opspilot-p1-10-provider-list-batch-20260915.xml)。测试验证三个阿里云账号和
两个区域的响应计数以及固定四条 `SELECT`；未替代 PostgreSQL 执行计划或真实 Provider 调用。

## P2-18 后续修复：SSH Host Key 失败关闭

SSH 默认使用 `RejectPolicy`，未知主机不会被静默加入信任；只有显式审阅过的 TOFU 注册路径可启用
`auto_add_policy`。`known_hosts` 文件读取或解析失败会终止连接设置，不再记录 warning 后继续接受
密钥。专项 **2 passed、0.18 秒**，证据：[JUnit](evidence/opspilot-p2-18-ssh-host-key-20260915.xml)。
现网仍须预置 known_hosts，并完成首次信任和密钥变更审批流程。

## P2-20 后续复核：自动化本机目标绕过

自动化执行目标已通过 `ipaddress` 判断回环和未指定地址，并将 IPv4-mapped IPv6 还原为 IPv4
后再判断；`localhost` 比较也会移除尾点并忽略大小写。专项复核 **5 passed、15 deselected、
0.28 秒**，证据：[JUnit](evidence/opspilot-p2-20-local-target-20260915.xml)。覆盖
`127.0.0.2`、`0.0.0.0`、`::`、`::ffff:127.0.0.1` 和 `LOCALHOST.`；未建立 SSH 连接。

## P2-19 追加：Kubernetes API 受控目标白名单

新增 `KUBERNETES_API_ALLOWED_TARGETS`，受保护环境只能保存其中精确主机名或 CIDR 范围内的
HTTPS Kubernetes API 地址；未配置或未命中均返回 422。测试/开发环境未配置时维持本地兼容。
专项 **2 passed、17 deselected、0.64 秒**，证据：
[JUnit](evidence/opspilot-p2-19-k8s-allowlist-20260915.xml)。未解析或访问真实集群，生产需配置
并验证实际控制面地址。

## 回归修复：用户启停路由

`PUT /api/users/{id}/status` 在用户更新路由同步化后仍错误地 `await` 该函数，导致拥有
`user:disable` 权限的请求返回 500。现已改为同步调用；权限回归 **1 passed、40 deselected、
10 条既有 Pydantic 警告、10.98 秒**。该测试使用临时 SQLite/FakeRedis。

## P2-16 后续修复：生产凭据主密钥失败关闭

`CredentialEncryptionService` 在 production、staging 等受保护环境只接受
`CREDENTIAL_MASTER_KEY`；缺失时拒绝初始化，不再回退到通用 `AES_SECRET_KEY`。开发和测试环境
保留兼容回退以读取本地旧夹具。新写入改为保存随机 PBKDF2 盐的 `v2.<salt>.<Fernet-token>` 格式，
并能继续解密历史固定盐密文。专项 **3 passed、23 deselected、0.85 秒**。存量密文重写和真实凭据
轮换仍需受控迁移，故 P2-16/P2-17 不视为完全关闭。

### P2-17 追加：SSH 凭据事务化轮换

`CredentialEncryptionService.rotate_key(new_master_key, db)` 现要求调用方显式传入数据库会话，
不会提供 HTTP 接口或记录任何密钥。它在嵌套事务中锁定 SSH `ops_host_credentials`，先解密和暂存
全部密码/私钥字段，再以新主密钥重写；任一历史密文损坏时会回滚 savepoint，先前记录保持不变。
专项 **3 passed、23 deselected、1.83 秒**，覆盖随机盐、旧格式兼容、重加密及损坏密文不部分写入。

实际轮换仍须在维护窗口内按 Runbook 执行：备份并验证可回滚、运行受控脚本、提交数据库事务、再切换
`CREDENTIAL_MASTER_KEY` 并重启服务，随后抽样验证旧密钥不能解密。该方法只覆盖 SSH 凭据表；由
`core.crypto` 保存的其他密文仍需独立盘点和轮换计划。

## S5/P0-06：www.ichctl.com HTTPS

证书已安装并匹配 `www.ichctl.com`/`ichctl.com`；nginx 启用公网 80 到
`https://www.ichctl.com` 的 301 跳转和公网 443 TLS 1.2/1.3 入口。`nginx -t`、重启、
公网 HTTP 301、HTTPS 200、HSTS（300 秒试运行）和 CSP 均已验证。无凭据 WSS 已完成 `101` 升级并
由应用以 `1008 Unauthorized` 关闭。证书续期责任、真实授权 WSS 和长期 HSTS 仍需随正式运行继续验收。

`deploy/nginx/check_tls_certificate.sh` 可由监控或定时任务调用，默认在证书 21 天内到期时返回
非零；对当前证书的本机检查通过，显示到期日为 2026-12-14。
`opspilot-tls-expiry-check.timer` 已安装并启用；立即执行的检查以状态 0 成功结束，下一次计划为
2026-09-17 00:01 CST。该定时器只检测临期证书并写入系统日志，尚不是自动续期或告警投递。
