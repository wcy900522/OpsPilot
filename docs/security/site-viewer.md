# OpsPilot 全站只读角色

## 使用范围

系统管理员可在「系统管理 → 用户」为独立个人账号分配内置角色「全站只读」`site_viewer`。多人使用时应分别创建账号，以便按人审计和撤权。首次登录要求修改初始密码，完成前不返回业务权限。通过受保护的连接交付和更换初始密码，改密后移除服务器上的临时凭据文件。不要通过公网 HTTP 传输凭据。

该角色覆盖 13 个一级导航入口，包含成本、日志、审计、用户及权限目录等敏感信息的查看权限。资产清单、业务系统、应用、流水线、成本以及集群目录和汇总跨负责人可见。主机审计、集群命名空间内的对象和私有知识空间仍需各自的数据范围授权。仅向确有跨模块查看需求的人员分配。

## 维护规则

- `backend/app/core/site_viewer.py` 维护允许的权限码及资源、动作映射。新增权限不会自动加入。启动时 `init_default_data.py` 校验内置角色并同步授权。如遇同名或同编码的其他角色，先核对其使用者和授权。
- `backend/app/services/rbac_service.py` 在权限校验和用户资料中应用同一份清单，禁止手工修改该角色的权限。主机资源 `view` 可查询全局库存，`audit` 需要对象授权，其他资源操作均拒绝。
- `backend/app/api/deps.py` 对经过统一认证依赖的请求执行方法限制。允许 GET、HEAD、OPTIONS，以及明确列出的会话续期、退出、本人改密、监控查询和记录本人文档访问的 POST。资源权限、角色和首次改密检查继续生效。
- 新接口需复用认证依赖、显式声明权限并检查数据范围。读取请求不应产生业务写入。自定义认证通道和长连接需单独执行权限检查。变更清单时同步更新 `backend/tests/test_site_viewer.py`。
- 系统管理页按权限控制写入入口，角色详情在只读模式下仅列出已分配项。后台仍独立执行授权校验。

## 2026-12-14 数据可见性修复与生产验证

原先账号具备菜单及功能权限，资源授权和负责人过滤仍会返回空集，部分读取接口还要求管理员角色。此次修改适用于所有 `site_viewer` 用户。普通 `viewer` 继续使用原有数据范围。

- `rbac_service.py`、`finops_service.py` 统一资源和负责人查询范围。`kubernetes_access_service.py`、`application_service.py`、`k8s_management.py` 和 `kubernetes_center.py` 区分目录与命名空间授权，保留真实授权标志。
- `api/deps.py` 和 `accounts`、`sync_tasks`、`cloud_product_catalog`、`dashboard`、`cloud_resource_center` 五个接口模块仅为 7 个 GET 查询提供管理员角色例外，仍检查对应查看或成本权限。云账号摘要不读取密钥、备注或配置，任务摘要不读取错误原文。同步成本、配置、终端和资源管理操作未开放。
- 前端修改 `router/index.ts`、`Accounts.vue`、`ResourceActionDropdown.vue`。用户可浏览云账号及同步记录，账号页仅保留刷新，终端连接和资源对账分别按操作权限判断。

仓库分支 `feature/knowledge-center-phase1`，基线 `71ca470`，保留原有未提交改动。发布目录 `output/releases/site-viewer-data-20261214` 基于上一生产包，仅同步本次涉及的代码和路由差异。无数据库迁移，无账号改密。仓库专项与回归共 26 项通过，候选包单独复跑其中 24 项通过。Vite 构建通过，线上 334 个文件与候选指纹一致，其中 129 个新增静态资源通过本机 Nginx 校验。API 就绪，调度与 Nginx 正常。

使用生产数据库只读事务加载该账号的角色和有效权限，直接调用已发布版本的权限依赖、处理函数与服务，结果如下。数量为发布时快照。

| 查询 | 结果 |
| --- | --- |
| 有效权限、通过的 GET 角色例外 | 30、7 |
| 总览可展示活跃资源、多云列表 | 各 89 |
| 云账号、同步记录、云产品 | 6、3445、17 |
| 应用、流水线、集群目录 | 3、2、1 |
| 2026 年 12 月成本明细 | 5 |
| 业务系统目录 | 全量查询为 0，应用单独统计 |

Playwright 用真实只读摘要挂载云账号组件，核对 6 张卡片、同步数值和刷新，确认无凭证字段或管理按钮。候选及生产的 `/cmdb/accounts`、`/cmdb/sync-tasks`、`/dashboard` 未登录访问均正确跳转登录页，无浏览器错误。未使用用户密码或已有会话，未完成登录后的全站浏览器验收，未测试实时集群探测。证据位于上述发布目录的 `data-extended.log`、`rbac-test.log`、`build.log`、`browser.log`、`accounts-component.png` 与 `production-login.png`。

## 数据可见性修复回滚

1. 使用 `/work/my_cmdb/backups/site-viewer-data-20261214` 的 `before.sha256`、`candidate.sha256` 和两份源码指纹清单核对版本。当前入口应为 `b11c1e0a26274239e62c2cd20b2c9349ebf7ed4e884a57bcd9e01ae5eb15c282`，API 工作目录应为本次发布目录下的 `backend`，服务覆盖文件应匹配备份中的 `new.conf`。若有后续变更，停止直接回滚。
2. 核对备份 `dist/index.html` 为 `2a8fc11a4b6f4448f006c4b393fe16e61c3a1363bb75f546186667d41f77c88a`，旧资源仍可用。通过仓库规定的 `run-guarded.sh` 串行操作，将备份入口按 0644 复制到 `frontend/dist` 下同目录临时文件，原子重命名为 `index.html`。保留新旧静态资源。
3. 将备份中的 `site-viewer.conf` 原子恢复至 `/etc/systemd/system/infracontrolhub-api.service.d/site-viewer.conf`。执行 `systemctl daemon-reload`，确认工作目录指向上一版本 `output/releases/site-viewer-20261214/backend`，执行 `systemctl restart infracontrolhub-api`。核对进程工作目录、`/api/health/ready`、入口指纹和登录跳转。此操作保留账号及只读限制，会恢复此前较窄的数据范围。

## 2026-12-14 初次上线记录

创建启用的 `site_viewer` 账号并记录操作审计。现有 101 项权限中，角色校验允许 30 项，拒绝 71 项。其他六个角色的授权快照一致。18 项自动化测试通过。没有数据库结构变更。

前端构建通过。用实际授权执行菜单过滤，显示 13 个一级入口。Playwright 使用数据库只读查询的角色和权限目录挂载角色组件，确认 30 个已授权叶节点，无复选框和编辑操作。构建产物及线上入口的未登录用户访问角色页均跳转登录页。保留首次强制改密，未使用该账号做登录后的全站端到端验收。权限目录校验不等于逐个 API 测试。

发布目录为 `output/releases/site-viewer-20261214`，包含 `rbac-test.log`、`build.log`、`browser.log`、`role-component.png` 和 `production-login.png`。前端 334 个构建文件校验通过，保留旧静态资源。API 就绪检查正常。

## 初次上线回滚（仅适用于上一版本）

1. 管理员先停用所有使用该角色的账号并确认会话已失效，防止旧代码缺少只读限制。若仅需收回个人访问权，到此结束。
2. 核对当前入口、API 工作目录及服务覆盖文件仍属于本次发布。如有后续发布，停止直接回滚，按当前版本重新评估。
3. 对照 `/work/my_cmdb/backups/site-viewer-20261214` 下的 `before.sha256` 和 `candidate.sha256`。确认在线 `frontend/dist/index.html` 的 SHA-256 为 `2a8fc11a4b6f4448f006c4b393fe16e61c3a1363bb75f546186667d41f77c88a`，备份 `dist/index.html` 为 `92a7659ec966cd4cf69bdf56ba88fce14ad4c983e61c3523c79fbffa0b7950ab`。核验旧静态资源仍可读后，将备份入口以 0644 权限复制到在线入口同目录的临时文件，再用原子重命名替换入口。保留两版静态资源。
4. 将 `/etc/systemd/system/infracontrolhub-api.service.d/site-viewer.conf` 移至备份目录，执行 `systemctl daemon-reload`，确认 API 工作目录恢复为 `output/releases/knowledge-center-phase1-20261209/candidate/backend` 对应的绝对路径，再执行 `systemctl restart infracontrolhub-api`。
5. 检查就绪接口 `/api/health/ready`、登录跳转及前端入口指纹。核对账号仍处于停用状态。保留角色、用户及审计记录，不清理历史数据。
