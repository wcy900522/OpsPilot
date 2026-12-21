# OpsPilot 云账号 AK/SK 安全评估

评估日期为 2026-11-23。AK 指云 API 访问标识，SK 指用于签名的配对秘密。

## 执行摘要

整体风险为**高，当前超管密钥按紧急优先级处置**。用户确认现用云厂商密钥全部具有超管权限，可以读取、写入和执行云资源操作。正式环境 6 个云账号的 12 个 AK/SK 字段均带有应用层加密格式标记，云账号接口对匿名请求返回 401。一组有效的 AK/SK 泄露后，攻击者可直接在对应云账号的授权范围内操作。API 和调度进程均具备解密条件，进程失陷可能放大为多云事件。站点录入以及百度云部分资源接口和阿里云旧版账单接口仍存在 HTTP 传输。实际密钥泄露或滥用需要结合各云厂商的调用审计和旧密钥处置记录判断。

## 范围与假设

- 范围覆盖云账号录入、连接测试、同步、产品目录中的采集记录、账单、资源操作，以及相关密文、配置、备份和错误记录。依据包括当前工作区源码、正式主机只读探测和已安装 SDK 的离线检查。
- 生产数据库核验只返回格式、缺失和覆盖项计数。SDK 协议检查仅初始化客户端或请求对象。云侧授权、调用历史、备份内容、历史副本和外部网络路径留待核查。
- 用户确认现用 AK 均具备超管读写和执行权限。具体云侧主体类型、逐项 IAM 策略、来源 IP 限制、调用活动及旧密钥撤销状态待通过厂商记录核实。

## 系统模型

### 主要组件

Vue 云账号页面提交凭据，Nginx 转发给 FastAPI，PostgreSQL 保存云账号及采集记录，API 和调度服务通过厂商适配器发起云 API 签名请求。两项服务以 `opspilot` 用户运行，启用了 `NoNewPrivileges` 和 `ProtectSystem=strict`。主机探测显示 API、PostgreSQL 和 Redis 的相关服务端口绑定在回环地址。 [前端表单](../../frontend/src/views/cmdb/Accounts.vue#L236) · [Nginx 配置](../../deploy/nginx/cloudcmdb.conf#L59) · [API 服务](../../deploy/systemd/infracontrolhub-api.service#L6) · [调度服务](../../deploy/systemd/infracontrolhub-scheduler.service#L7)

### 数据流与信任边界

- 浏览器 → Nginx → API。新增和修改请求体携带 AK/SK，Axios 附加 Bearer 令牌。正式入口在 80 端口接受 HTTP，主机检查未见 443 监听。Nginx 对登录限速，后端检查令牌签名、吊销状态、用户状态和 RBAC。SK 输入框使用密码遮罩，编辑时凭据字段为空。 [表单](../../frontend/src/views/cmdb/Accounts.vue#L114) · [请求拦截器](../../frontend/src/api/request.js#L15) · [认证和授权](../../backend/app/api/deps.py#L103)
- API → PostgreSQL。新增和更新分别用 AES-256-GCM 加密 AK 与 SK，生成独立随机 nonce 和认证标签。当前 6 行均有两项 `enc:v1` 标记，零空值。`enc:v1` 是格式标记，核验范围为格式计数。读取逻辑仍兼容旧的无前缀明文，清理遗留数据后可改为拒绝这类值。 [存储逻辑](../../backend/app/services/account_service.py#L100) · [加解密实现](../../backend/app/core/crypto.py#L22)
- 配置文件 → API 和调度进程。`AES_SECRET_KEY` 由应用配置加载，通过 SHA-256 派生数据加密密钥。生产设置使用显式非默认值，配置文件权限为 `0640 root:opspilot`。API 和调度进程调用厂商 SDK 时可解密密钥，解密后凭据进入进程内存。 [配置校验](../../backend/app/core/config.py#L166) · [主密钥派生](../../backend/app/core/crypto.py#L26) · [适配器工厂](../../backend/app/services/providers/__init__.py#L67)
- 后端 → 云厂商。凭据用于签名。百度云 BCC、BOS、DNS 和阿里云旧版 BSS 账单接口的安装版 SDK 对相关客户端或请求默认选用 HTTP。生产账号及启用的厂商注册表均无相关端点覆盖项。百度云账单及阿里云部分库存辅助请求显式配置 HTTPS。 [百度云适配器](../../backend/app/services/providers/baidu.py#L182) · [阿里云账单](../../backend/app/services/providers/aliyun.py#L184) · [百度云 HTTPS 配置说明](https://intl.cloud.baidu.com/en/doc/BOS/s/5jwvyrf21-intl-en)
- API → 页面、审计与错误记录。云账号列表返回 AK 掩码，SK 字段仅用于写入。账号请求整体脱敏，变更快照只保留状态和配置存在性等元数据。连接测试和部分同步分支仍可能传递原始 SDK 异常文本。账号备注和通用厂商配置属于普通字段，会保存并回传，应只存业务配置。产品目录的账号采集记录从数据库读取历史观察，需管理员权限。 [账号响应](../../backend/app/services/account_service.py#L50) · [审计中间件](../../backend/app/middleware/operation_log.py#L383) · [连接测试](../../backend/app/services/account_service.py#L150) · [目录采集记录](../../backend/app/api/cloud_product_catalog.py#L47)

```mermaid
flowchart LR
    B["管理员浏览器"] -->|HTTP| N["Nginx"]
    N --> A["API 与同步调度"]
    K["主机密钥配置"] --> A
    A -->|密文| D["PostgreSQL"]
    A -->|签名请求| C["云厂商 API"]
    A --> E["审计与错误记录"]
    D --> F["数据库备份"]
```

## 资产与安全目标

| 资产 | 影响 | 安全目标 |
| --- | --- | --- |
| AK/SK 和应用加密主密钥 | 可影响单个云身份或应用管理的多个云账号 | 机密性、完整性 |
| 管理员口令和会话 | 可管理云账号或发起授权范围内的资源动作 | 机密性、完整性 |
| 库存、账单、同步状态和审计 | 泄露基础设施信息，错误结果影响资产与运维判断 | 机密性、完整性、可用性 |
| 数据库和历史备份 | 可能同时暴露密文、基础设施清单和历史事件 | 机密性、完整性、可恢复性 |

## 攻击者模型

- 网络路径上的观察者或中间人可访问无 TLS 保护的流量。远程访客可访问 Nginx 暴露的入口，访问云账号数据仍受后端鉴权约束。
- 已取得管理员会话的攻击者可在该角色的授权范围内管理云账号、提交连接检查或资源操作。取得应用进程或主机读取能力的攻击者可能获得解密条件。
- 单独持有数据库密文的攻击者还需要对应主密钥，或需要其他可恢复凭据的独立泄露路径。实际可调用的云 API 受云 IAM 策略和云侧来源限制约束。

## 入口与攻击面

| 入口 | 权限或通道 | 关键证据 |
| --- | --- | --- |
| `/api/accounts` 读写及连接测试 | 读权限或厂商管理权限，加管理员门槛 | [账号 API](../../backend/app/api/accounts.py#L41) |
| 手动和定时同步、厂商健康检查 | 手动同步需管理员和同步权限，调度从库加载账号 | [同步入口](../../backend/app/api/accounts.py#L121) · [同步服务](../../backend/app/services/sync_service.py#L368) · [厂商健康检查](../../backend/app/api/cloud_resource_center.py#L276) |
| 资源生命周期、批量操作、账单 | 资源动作受 RBAC 和对象权限约束，云侧权限最终决定执行结果 | [批量入口](../../backend/app/api/cloud_resource_center.py#L166) · [云端动作](../../backend/app/services/cloud_resource_center_service.py#L803) |
| 厂商出站地址和错误返回 | 管理员配置与厂商 SDK 的网络边界，部分地址可覆盖 | [配置合并](../../backend/app/services/providers/__init__.py#L70) · [百度云端点](../../backend/app/services/providers/baidu.py#L86) |
| 配置与备份 | 主机文件访问、备份分发或仓库历史 | [历史事件记录](phase-0/Credential-Incident-Closure.md) |

## 主要风险路径

1. 网络流量观察 → 录入的 AK/SK 或管理员会话暴露 → 云端或平台上的越权操作。
2. 云 API 出站流量被观察或篡改 → 签名请求和返回数据暴露 → 资产或账单结果受影响。
3. 应用进程失陷，或主密钥与数据库备份同时泄露 → 多个云账号凭据可被解密。
4. SDK 异常包含敏感上下文 → 原始异常进入响应、同步记录或运维日志 → 扩大可接触范围。
5. 历史备份仍留在克隆、缓存或归档 → 旧密文和台账继续暴露 → 旧密钥仍有效且可恢复时扩大影响。
6. 过度授权的长期 AK/SK 被取得 → 超出采集用途的云 API 操作 → 资源、费用或权限受影响。
7. 特权配置被改动 → 后端向非预期地址发送请求 → 内网边界和云请求数据可能受影响。

## 风险分级与处置

| ID | 威胁来源与前提 | 影响与现有控制 | 建议及检测 | 可能性 | 影响 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TM-001 | 浏览器到站点为 HTTP，需能观察或篡改访问链路 | 可直接暴露两项密钥、口令或令牌。RBAC 和落库加密在应用层提供保护 | 用受信任证书启用 HTTPS/WSS。80 端口只重定向，启用前通过 VPN 或 SSH 隧道管理。复核 HTTP 时段云调用与管理员日志 | 中，取决于录入与访问路径 | 高，可直接取得凭据 | 高，立即处理 |
| TM-002 | 百度云部分采集与阿里云旧版账单接口默认 HTTP | 暴露 AK 标识、有效期内的签名请求和返回数据。厂商 SDK 在本地用 SK 签名 | 显式要求 HTTPS 和证书验证。用合成凭据检查协议，限制到批准域名并监测 HTTP 出站 | 中，已验证默认配置 | 高，可影响基础设施数据完整性及账单机密性 | 高 |
| TM-003 | 取得应用进程能力，或同时取得配置与密文 | 一把应用主密钥可解密现有账号。权限位和服务隔离降低普通用户访问机会 | 采用 KMS 信封加密或专用密钥管理服务，最小化解密身份，分离主密钥与备份。监测密钥读取和异常解密 | 中，需要主机、进程或组合访问 | 高，可跨多个云账号 | 高 |
| TM-004 | SDK 错误中出现凭据、签名或请求上下文 | 可扩散到同步记录、测试连接响应和日志。专用审计已脱敏，部分适配路径使用 `safe_error` | 所有路径统一返回稳定错误码与厂商请求 ID。用合成凭据做泄漏回归，对历史日志做授权脱敏扫描 | 中，取决于厂商或 SDK 错误内容 | 中，取决于被包含内容 | 中 |
| TM-005 | 历史 dump 进入远端 Git，旧副本仍可能存在 | 审计记录显示历史 dump 含凭据密文和台账。主要分支与相关标签历史已清理，旧凭据撤销证据待补 | 按云账号核对轮换、禁用与云审计。保护历史归档和备份，核对克隆、缓存及制品清理记录 | 中，取决于残留副本、旧主密钥及旧凭据有效性 | 高，取决于历史凭据和台账 | 高 |
| TM-006 | 现用密钥均有超管权限，滥用需要取得有效凭据或具备其使用能力 | 单组泄露可影响对应云账号内的读写和执行。现有资源启停使用关联云账号的凭据，OpsPilot 的 RBAC 约束平台内操作 | 逐厂商创建专用采集身份，授予必要只读权限。把实际使用的变更动作迁至独立身份并限制动作及资源。支持时限制云 API 来源并迁移 STS/角色，启用云侧异常告警 | 中，已有多条暴露路径 | 高，可影响云资源、服务可用性和费用 | 紧急 |
| TM-007 | 有权修改账号或厂商配置，或配置数据失陷 | 部分适配器允许覆盖服务端点或目录 URL，天翼云部分出站路径已有 HTTPS 和域名检查 | 限定各厂商的官方域名和 HTTPS，约束重定向及出站网络，审计地址覆盖配置以及内网目标访问 | 低至中，需特权且当前无相关覆盖项 | 中，视出站和网络边界而定 | 中 |

在云控制台先审计现用超管密钥的调用来源与变更记录。通过受控通道逐厂商切换采集身份，验证资源同步及实际使用的账单功能后，再在云端禁用旧 AK 并核对失效。发现异常调用时按事件响应流程优先隔离相关密钥。现有启停功能如需保留，需先安排独立的变更身份。`AES_SECRET_KEY` 轮换需要迁移重加密或重新录入，否则现有密文无法使用。普通云账号编辑只更新 OpsPilot 的密钥副本，云端旧密钥由厂商侧管理。 [轮换 Runbook](credential-rotation-runbook.md#L121) · [阿里云 RAM 安全实践](https://www.alibabacloud.com/help/en/ram/product-overview/best-practices-for-identity-and-access-control) · [腾讯云密钥轮转](https://cloud.tencent.com/document/product/598/123925)

## 严重度校准

- 紧急处置适用于现用超管密钥叠加已确认的暴露路径、有效高权云密钥外泄，或观察到未授权云操作。事件认定以云侧记录等证据为准。
- 高适用于在用明文入口、应用级解密条件失陷、或者凭据事件的旧密钥失效尚待佐证。
- 中适用于依赖 SDK 返回敏感内容的错误记录、需特权修改的出站地址风险。
- 低适用于受管理员权限约束的 AK 局部掩码，以及仅包含配置存在性的审计快照。

## 后续复核位置

| 路径 | 复核点 | 相关风险 |
| --- | --- | --- |
| `deploy/nginx/`、`frontend/src/views/cmdb/Accounts.vue` | 强制 HTTPS/WSS，验证 HTTP 仅重定向及安全录入 | TM-001 |
| `backend/app/services/providers/` | SDK 传输协议、端点审批、异常脱敏覆盖 | TM-002、TM-004、TM-007 |
| `backend/app/core/crypto.py`、`deploy/systemd/` | 统一密钥版本、禁止旧明文回退、进程与密钥权限隔离 | TM-003 |
| `docs/security/phase-0/Credential-Incident-Closure.md` | 旧密钥失效证明、历史副本与云侧调查 | TM-005 |
| `backend/app/services/cloud_resource_center_service.py` | 将采集、账单和变更调用绑定到适当的云身份 | TM-006 |

## 证据边界

已覆盖浏览器、API、存储、进程、云厂商和审计边界。生产证据来自端口和服务状态、匿名接口响应、文件权限、脱敏计数。出站默认协议来自当前安装版 SDK 的本地对象配置。现用 AK 的超管权限由用户确认，历史事件依据既有审计纪要。具体 IAM 策略、调用活动和旧密钥轮换记录待通过云厂商核实。

## 本轮加固与验证

- 云账号录入使用密码类型保护日志表示，提交的新值拒绝内部密文格式。沿用现有 AES-256-GCM 密文格式，留空编辑继续使用原凭据。合成凭据验证了加密写入、解密调用、校验失败及云账号响应。 [账号 Schema](../../backend/app/schemas/cloud_account.py) · [凭据回归](../../backend/tests/test_cloud_credential_protection.py)
- 百度云签名调用统一使用官方 HTTPS 端点。阿里云旧版账单和通用 RPC 显式使用 HTTPS 并校验证书。正式宿主机对本轮涉及的 7 个典型厂商端点完成了启用证书校验的 TLS 握手，握手使用公开网络信息。 [百度云客户端](../../backend/app/services/providers/baidu.py) · [阿里云账单客户端](../../backend/app/services/providers/aliyun.py)
- 连接、同步、资源操作、账单和 SDK 日志的错误文本过滤常见认证字段及当前已知凭据。云资产详情、历史和任务响应过滤常见敏感字段，新增采集结果在保存前也应用该过滤。 [脱敏实现](../../backend/app/core/secret_redaction.py) · [凭据回归](../../backend/tests/test_cloud_credential_protection.py)
- 本轮全量后端回归 1,271 项通过、3 项跳过。最终 SDK 证书校验加固后，相关 77 项回归通过。正式 API 就绪返回 200，匿名云账号请求返回 401。
- 改动在工作区通过验证，正式后端发布及真实带签名的云 API 验收待安排。现用超管 AK 的云侧替换与撤销、备份事件闭环、管理员入口安全传输仍需处理。备案期间通过受控私网、VPN 或 SSH 隧道录入及更换云 AK。

## 保留现有云 AK 的库内加密升级

按当前业务约束继续使用现有云 AK。库内升级使用独立随机 256 位密钥、AES-256-GCM、每次加密的随机 nonce，并把云账号 ID、厂商和字段名加入认证数据。篡改、跨账号互换、AK/SK 对调都会导致认证失败。升级保持云厂商侧身份和原始 AK/SK 值，数据库表结构兼容。数据库备份和专用密钥文件分开保管。 [凭据加密实现](../../backend/app/core/cloud_credentials.py) · [AES-GCM 认证数据](https://cryptography.io/en/45.0.0/hazmat/primitives/aead/)

### 启用与回退顺序

1. 在正式主机以安全权限生成 32 字节二进制密钥文件，放在应用仓库、普通备份和站点目录之外。原生部署可用专用目录内的 `root:opspilot`、`0640` 文件，并单独保管该密钥的恢复副本。`.env` 只配置 `CLOUD_ACCOUNT_KEY_FILE` 的绝对路径。保留原 `AES_SECRET_KEY` 供已有数据和回退使用。
2. 先让 API、调度和其他云凭据读取进程载入兼容版本及相同密钥文件，保持 `CLOUD_ACCOUNT_BOUND_WRITES=false`。在后端工作目录运行 `python -m scripts.cloud_credential_encryption`，进行只读校验。它只输出账号和凭据格式计数。
3. 所有读取进程可读取两种格式后，开启 `CLOUD_ACCOUNT_BOUND_WRITES=true`，先确认普通查询、账单和同步可用，再运行 `python -m scripts.cloud_credential_encryption --apply`。迁移锁定相关账号行，在同一个事务内重加密并逐项验证解密结果，失败则回滚。迁移后用默认只读模式确认绑定密文数量，并验收原有云 API 调用。
4. 需要退回只认识旧密文的后端时，先关闭新版写入并保留专用密钥文件，让所有服务装载该设置。运行 `python -m scripts.cloud_credential_encryption --restore-legacy` 后以只读模式确认绑定密文为零，再切回旧后端。备份恢复后使用与备份相配的密钥，避免直接替换正在使用的密钥文件。

这项防护针对数据库或备份单独外泄、密文被篡改和跨账号误用。运行中的 API 和调度仍须解密以完成签名，因此主机和服务进程的访问控制仍是安全边界。浏览器到系统的传输安全由 HTTPS 或受控管理通道提供。 [升级工具](../../backend/scripts/cloud_credential_encryption.py)

兼容版本全量回归 1,275 项通过、3 项跳过。发布前只读检查确认 6 个账号的 12 个旧版密文均可解密，明文计数为零。

### 正式启用记录

2026-11-23 15:29 CST，API 和调度完成兼容切换并启用新版写入。正式库的 6 个云账号共 12 个凭据字段已在同一事务内转换为 `enc:v2`，逐项核对解密值与切换前相同。迁移后以生产服务用户验证全部字段可解密，旧格式和明文计数均为零。

切换前后六家云厂商的实际只读调用和阿里云账单查询均成功。API 就绪和调度心跳正常，匿名云账号查询返回 `401`。阿里云旧 SDK 仍提示 TLS SNI 兼容性警告，签名请求成功。旧密文备份已核对哈希，专用密钥及本机仅 root 可读的恢复副本存放在应用和普通数据库备份之外。 [发布与验收记录](../../output/releases/cloud-credential-encryption-20261123/release.json) · [回退工具](../../output/releases/cloud-credential-encryption-20261123/release.py)

### 正式启用后的安全复评

- 正式复查确认 6 个账号的 12 个字段均为 `enc:v2`，且能以服务身份通过完整性校验。普通数据库副本只包含密文。生产专用密钥文件为 `0640 root:opspilot`，同机恢复副本和迁移前密文备份均为 `0600 root:root`。API 和数据库绑定回环地址，匿名账号查询返回 `401`。 [发布基线](../../output/releases/cloud-credential-encryption-20261123/release.json)
- 整体风险仍为高。API 或调度进程具备解密能力，一组可用的超管 AK/SK 足以影响对应账号的云资源。正式管理入口仍为 HTTP，登录和录入链路需要通过受控管理通道保护。云侧来源限制和异常调用监测情况待厂商侧核验。 [服务解密路径](../../backend/app/services/providers/__init__.py#L67) · [正式入口配置](../../deploy/nginx/cloudcmdb.conf#L18)
- 回退备份保存同一组现用凭据的旧版密文。取得旧备份及对应旧主密钥仍可能恢复凭据。服务继续兼容旧版密文和历史无前缀值，回退窗口结束后可评估收紧正式读取格式。历史 Git 备份事件与现用凭据的关联及旧凭据失效证据仍需从厂商记录核对。 [兼容读取](../../backend/app/core/cloud_credentials.py#L71) · [历史事件记录](phase-0/Credential-Incident-Closure.md)

### 公网场景下的数据泄露复查

本节聚焦身份、接口授权、业务数据和凭据。依据为代码审查、正式入口的匿名状态码及正式库聚合计数。当前云账号、资产列表、日志审计三个实测入口均拒绝匿名访问并返回 `401`。

| 风险 | 核查结果 | 处置优先级 |
| --- | --- | --- |
| 日志审计缺少资源级过滤 | 日志中心的兼容审计接口仅检查 `log:view`，直接汇总已存储的命令文本和登录记录，查询缺少操作人或资源审计范围。正式库有 10 条命令记录和 5 条登录记录。本次统计中唯一活跃非管理员账号没有 `log:view`，但默认查看者和开发角色包含该权限。 | 高。单独授予运维审计权限，按资源范围过滤并脱敏。 [入口](../../backend/app/api/log_center.py#L183) · [查询](../../backend/app/services/log_center_service.py#L323) · [默认角色](../../backend/app/database/init_default_data.py#L162) |
| 日志数据源授权粒度过粗 | 检索和实时日志使用配置的服务凭据，应用入口检查 `log:view`，服务查询未按调用者校验数据源或索引范围。正式库当前启用的日志 Provider 数为零。后续接入时，暴露范围取决于后端日志身份权限。 | 高，取决于接入与授权。按数据源、索引或业务空间限制查询，入库与响应同时脱敏。 [入口](../../backend/app/api/log_center.py#L172) · [服务查询](../../backend/app/services/log_center_service.py#L306) |
| 管理身份或服务进程失陷 | 本地登录为密码与限速，需单独核实公网接入层是否有 MFA。管理员身份可读取广泛业务数据及触发授权动作。服务进程可解密现用超管凭据，潜在范围更广。 | 高，影响最大。管理身份加入 MFA 和网络访问限制，保持进程及加密密钥隔离，核对云侧来源限制和异常调用。 [登录](../../backend/app/api/auth.py#L32) · [解密签名链路](../../backend/app/services/providers/__init__.py#L67) |
| 全局汇总和大批量导出 | 部分总览按平台全量统计，`cloud_resource:view` 只约束入口。账单 CSV 按业务系统范围查询，但入口沿用查看权限，单次上限为 100,000 条。 | 中。确认全局汇总是否应对普通用户开放，账单设置独立导出权限及审计。 [总览](../../backend/app/api/dashboard.py#L45) · [账单导出](../../backend/app/api/finops.py#L518) |

以上确认了代码和授权边界。生产日志检查仅返回记录数，实际历史泄露或滥用需通过平台和云厂商的调用审计判定。 [OWASP API 对象级授权](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/)

### 公网访问前的权限加固

- 日志中心的兼容审计入口要求运维审计权限，并在查询和计数前按资源授权过滤。日志中心与云资源审计只展示 SSH 命令摘要。普通云资源事件接口排除命令审计。共享日志源目前使用平台服务身份，所以总览、数据源配置、检索和实时日志都要求管理员身份。更换日志服务地址需要为新地址重新配置认证，连接测试只返回状态，检索响应过滤常见凭据字段。 [日志入口](../../backend/app/api/log_center.py) · [云资源审计入口](../../backend/app/api/cloud_resource_center.py)
- 资产总量、分布、地域、治理和趋势按当前用户的资源范围计算。首页的跨模块动态沿用各模块权限和可用的数据范围，省略同步及执行原始错误和发布备注。旧版全局费用与产品汇总仅供管理员访问，FinOps 继续按业务范围查询。 [总览接口](../../backend/app/api/dashboard.py) · [总览服务](../../backend/app/services/dashboard_service.py)
- 账单 CSV 同时要求 `finops:cost_read` 和 `finops:cost_export`，按授权业务范围导出并禁止客户端缓存。新增导出权限默认仅授予管理员。操作审计记录操作者、账期、返回条数和是否按范围筛选。 [账单导出](../../backend/app/api/finops.py) · [操作审计](../../backend/app/middleware/operation_log.py)

#### 正式环境管理员保护启用条件

1. 确认每位活跃管理员的账户 ID。为每个账户生成独立的随机 TOTP 密钥，并通过私密渠道完成认证器登记。`ADMIN_MFA_SECRETS_FILE` 指向应用和普通备份目录之外的绝对路径。文件使用 `root:opspilot`、`0640`，JSON 中以管理员 ID 的字符串为键，值为至少 20 字节随机数据的 Base32 编码。密钥和恢复副本全程限制访问。
2. 先发布兼容的前端和后端，再配置 `ADMIN_ACCESS_CIDRS`，填写获准的管理网络或 VPN 出口，多个 CIDR 用逗号分隔。检查反向代理会覆盖客户端 IP 请求头，`TRUSTED_PROXY_CIDRS` 仅信任实际代理，应用识别到的来源为预期的管理员地址。验收时保留受控恢复通道。
3. 配置 `ADMIN_MFA_SECRETS_FILE` 并重启 API。启用后旧的密码单因素会话需要重新登录。验证允许网段内的登录、令牌续期和 WebSocket，以及其他来源的拒绝结果。轮换或移除 TOTP 密钥后重启 API，相关账户的旧会话随即失效。 [身份策略实现](../../backend/app/core/admin_access.py) · [环境配置](../../backend/.env.example)

隔离后端全量回归 1,281 项通过、3 项跳过。移动端浏览器通过管理员动态验证码登录、日志入口和接入配置限制、账单导出按钮权限验证。

#### 正式发布记录

- 2026-11-23 17:38 CST，正式 API 和调度已加载本轮权限修复。账单导出权限已入库，7 个受保护接口拒绝匿名请求。正式服务账号能读取 6 个云账号的 12 个 AES-GCM 字段，数据库版本与发布前一致。
- 2026-11-24 10:58 CST，正式前端已切换。上线核验通过 7 个页面入口和 286 个静态文件。正式页面以模拟角色验证动态验证码、日志入口和账单导出界面，并向正式 API 确认匿名访问返回 `401`。构建期间后台调度暂停了 58 秒，随后恢复并通过心跳检查。
- 管理员动态验证码和管理网段限制已随代码发布。正式启用仍需要管理员登记认证器并确认管理网段。 [发布记录](../../output/releases/public-access-hardening-20261123/release.json) · [浏览器验收](../../output/releases/public-access-hardening-20261123/production-browser.json) · [回退脚本](../../output/releases/public-access-hardening-20261123/release.py)
