# Phase 0 Gate 台账（2026-09-14）

状态依据：任务书 `OpsPilotV4.0-Next-Phase-Final-Tasks.md` 的 G0-1～G0-7、S1～S7 和 Go/No-Go 条件。只登记仓库中可核验的证据；不代填真实负责人、截止日期、运维结果或签字。当前 **Phase 0 = No-Go**。

| Gate / 包 | 状态 | 已有证据 | 尚缺的退出证据 | 责任角色 / 负责人 / 截止 |
|---|---|---|---|---|
| G0-1 基线隔离 | 未完成 | 代码基线与当前工作树在[续接报告](Continuation-2026-09-14.md)中注明 | 独立分支/worktree 路径、HEAD 与启动前 dirty 状态快照；当前工作树有大量既有未提交改动 | Tech Lead / 具体人未指定 / 未排期 |
| G0-2 变更冻结 | 未完成 | 未发现冻结批准记录 | Phase 0 涉及模块的冻结范围，以及 FinOps/Dashboard 改动不混入 Phase 0 的批准记录 | Product Owner / 具体人未指定 / 未排期 |
| G0-3 临时封堵 | 代码证据已有，发布证据未完成 | 自动化空作用域、对象授权、用户/RBAC 与测试结果见[代码报告](Code-Change-Report.md)及[测试报告](Security-Test-Report.md) | 部署版本、发布记录和真实入口确认 | Backend / 具体人未指定 / 未排期 |
| G0-4 TLS 链路确认 | 未完成；按用户 2026-09-14 安排，HTTPS 部署推迟到正式上线准备阶段 | 本地 nginx 仅 loopback HTTP；TLS 模板用临时自签证书通过语法检查 | 上线准备时确认实际域名、Browser→WAF/SLB/Proxy→OpsPilot 链路图、TLS 终止点及可信代理 CIDR；Phase 0 TLS Gate 仍未通过 | Ops / 具体人未指定 / 正式上线准备期排期 |
| G0-5 事件负责人 | 未完成 | [凭据事件结案文档](Credential-Incident-Closure.md)保留脱敏处置步骤 | Security Owner、仓库管理员、云账号管理员、CI 管理员的姓名/联系渠道与事件时限 | Security/Ops / 具体人未指定 / 未排期 |
| G0-6 隔离测试环境 | 已有代码验证，阶段证据需补签 | 2026-09-14 PostgreSQL 16 与 Redis 7 测试环境运行 681 项全量回归；SQLite 旧测试仍存在 | QA 确认本次环境符合任务书最低覆盖矩阵并签署；N-4 新增 3 项针对测试另见下文 | QA/Backend / 具体人未指定 / 未排期 |
| G0-7 回滚准备 | 未完成 | 代码报告描述兼容性及迁移边界 | 配置/镜像/数据库备份清单，入口与代码回滚步骤，桌面验证或演练结果 | Ops / 具体人未指定 / 未排期 |
| S1 凭据事件 | 未完成，阻断 Go | [结案模板](Credential-Incident-Closure.md)不含凭据明文 | 脱敏台账、100% 轮换、旧凭据逐项失效测试、云/CI/登录调查、历史清洗变更结果、所有远端/fork/cache/artifact/备份检查与重新 clone 回执 | Security Owner（A）、Ops/Cloud/CI 与 Repository Admin（R）；个人未指定、截止未提供 |
| S2 自动化安全 | 代码/测试有证据，真实执行验收未完成 | 调度到期任务现整批原子认领，ownerless/无效 cron schedule 会禁用；执行历史/日志改为仅本人或 admin 可读，越权日志返回 404。最新 API/服务专项回归 **81 passed、2 skipped**，并发行锁断言因本次未配置 PostgreSQL 而跳过，见[JUnit](evidence/opspilot-s2-execution-visibility-20260914.xml) | 在 PostgreSQL 测试环境执行多 worker 竞争用例；生产同构 staging 的授权矩阵与真实目标执行证据；失败、回滚和发布记录 | Backend Lead（A/R）、Security（C）、QA（R）；个人未指定、截止未提供 |
| S3 用户/RBAC | 实现与测试已有，发布边界未裁决 | 管理员重置改为后端生成一次性密码并吊销会话；服务/策略 4 passed、HTTP 2 passed；严格 RBAC schema 6 条新增用例通过；见[续接报告](Continuation-2026-09-14.md) | 记录其相对“Phase 0 不新增列”裁决的范围调整；确认 Schema Baseline 迁移 `0004` 与代码发布顺序；补真实浏览器/staging 验收 | Backend Lead（A/R）、DBA/Security/QA；个人未指定、截止未提供 |
| S4 登录/Token | 实现与测试已有，生产验收未完成 | 账号/IP 限流、Redis 故障策略和 Token 吊销已有测试；阈值首次触发会写脱敏 `security.alert` 事件，认证测试 26 passed | 在已确认代理链和正式 HTTPS 入口上复测限流；配置并演练生产日志采集/告警接收，补故障与回滚证据 | Backend（A/R）、Ops（R）、Security/QA；个人未指定、截止未提供 |
| S5 TLS | 未完成；按用户安排推迟到正式上线准备阶段，仍是上线前置 Gate | [TLS 记录](TLS-Deployment-Record.md)说明本地 HTTP 与临时证书检查边界及暂缓决定 | 正式上线前确认实际证书及续期责任，部署 TLS 1.2+、HTTP→HTTPS、HSTS/CSP，完成 WSS/API/上传检查、外部扫描和回滚演练 | Ops Lead（A/R）、Backend/Frontend（C）、Security（R）；个人未指定、上线准备期排期 |
| S6 WebSocket | 实现与模拟传输测试已有，真实联调未完成 | WebSocket 授权/撤销测试见报告 | staging HTTPS/WSS 下连真实 SSH/Kubernetes，验证撤权关闭、上游释放及耗时 | Backend（A/R）、Security/QA（R）；个人未指定、截止未提供 |
| S7 验收与签署 | 未完成，阻断 Go | 六份交付文档已存在；当前代码、测试及浏览器证据链接于[续接报告](Continuation-2026-09-14.md) | 同构 staging 人工验证、回滚演练、剩余风险 Owner/期限和正式风险接受；Product、Backend、Security、Ops/QA 四方签署 | Product Owner、Backend Lead、Security Owner、Ops/QA；具体人和日期未提供 |

## 本轮增加的 N-4 验证

`GET /logs`、`GET /logs/stream`、`GET /logs/download` 通过实际 `OperationLogMiddleware` ASGI 调用，针对性测试 **3 passed**：[JUnit 证据](evidence/opspilot-audit-n4-focused-20260914.xml)。这是 N-4 子项代码验证，不是生产 Pod 验证，也不关闭 Phase 9 的完整可观测性任务。

## P1-05 权限管理差异审计

用户管理、角色/权限管理和资源授权变更现提供提交后的 allowlist
`before/after` 快照；审计中间件再次脱敏并限制整个参数记录为 8KB。管理员
重置密码不记录临时密码或哈希。专项回归 **39 passed**，包含真实 RBAC 路由进入
审计中间件的断言：[JUnit](evidence/opspilot-p1-05-audit-change-20260914.xml)。
云账号、自动化、Kubernetes 访问授权/通用资源操作、ArgoCD Server/应用、Helm
生命周期、应用发布及 Kubernetes 导出任务已补充相应快照。关键写域联合回归
**134 passed**：
[JUnit](evidence/opspilot-p1-05-cross-domain-audit-20260915.xml)。其余写路由清单复核与
部署环境验证尚未完成，P1-05 仍不构成完整关闭。

## 解锁顺序

1. 任命 G0-5 事件负责人并安排 S1 轮换；按“轮换→旧凭据失效验证→历史清洗变更窗口→远端清理→重新 clone”顺序留证。
2. 按用户安排，TLS 配置留待正式上线准备阶段；届时 Ops 提供 G0-4 实际入口与证书/代理信息，完成 S5 部署、外部验证和回滚证据。此决定不关闭 Phase 0 TLS Gate。
3. 补齐 G0-1～G0-3、G0-6～G0-7 发布/测试证据，完成 S2～S4、S6 的真实环境验收，并记录 S3 发布边界调整。
4. 更新风险 Owner 与截止日期，由四方基于证据签署 Go/No-Go。
5. **只有 Phase 0 获得 Go 签署后**，下一阶段才启动 Schema Baseline；首个动作是只读生成 `Schema-Diff-Report.md`，人工审阅前不修改生产 Schema。

未提供真实负责人、日期、入口拓扑、证书或授权的凭据处置窗口，因此这些字段明确保持未指定；本台账不构成风险接受或上线批准。
