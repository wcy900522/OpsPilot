# InfraControlHub 全站导航只读审计

审计日期 2026-11-19。本报告以工作区当前 Vue Router 配置、侧栏生成和权限过滤代码、对应页面及后端 RBAC 定义为依据。使用 Vue Router 内存历史验证路由与跳转，使用默认角色权限和自定义权限样本还原侧栏。样本结果代表代码基线，线上角色实际可见范围由数据库授予的权限决定。

管理员当前有 **12 个一级入口、84 个二级节点、37 个三级节点**，共 **110 个可点击业务页面入口**。164 条路由记录引用 83 个独立页面组件，含 37 条标记为隐藏的记录和 32 条重定向记录，后两项有交集。静态检查发现 全部 83 个页面组件均通过 Vue 单文件组件解析且含模板。组件引用、路由标识、管理员菜单叶节点与图标检查均通过。32 个重定向均可到达目标页面。本阶段仅交付审计文档。

## 1. 一级菜单与职责

保留当前一级排序。前段按资产、应用、成本和交付组织，后段按容器运行、观测、审计、执行与系统配置组织。一级图标沿用现有配置。

| 位置 | 当前 | 建议 | 一级分组对应路径 | 业务职责 |
|---:|---|---|---|---|
| 1 | 平台运营总览 | 平台运营总览 | `/dashboard` | 跨域工作台。整项隔离在本次调整之外，名称、`Dashboard` 路由标识、地址、`dashboard:view`、图标、权限行为、页面功能及首位保持原样 |
| 2 | CMDB | CMDB 资产 | `/cmdb` | 统一资产台账、云账号接入及资产同步记录 |
| 3 | 云资源 | 多云资源 | `/cloud-resource-center` | 按云产品查看资源，操作资源生命周期，追踪任务、变更与厂商接入状态 |
| 4 | 应用与业务 | 应用与业务 | `/applications` | 业务系统、应用、环境、归属关系和拓扑 |
| 5 | FinOps 云成本 | 云成本治理 | `/finops` | 账单、费用归因、资源效率、优化和预算 |
| 6 | 交付中心 | 持续交付 | `/cicd` | 流水线、版本发布、发布审批、回滚及 CI/CD 平台接入 |
| 7 | 容器平台 | 容器平台 | `/kubernetes` | Kubernetes 集群、运行对象、Helm 和 Argo CD、租户范围及终端审计 |
| 8 | 监控与告警 | 监控告警 | `/monitoring` | 指标、监控对象、看板、SLA、告警事件与响应配置 |
| 9 | 日志与审计 | 日志审计 | `/log-center` | 日志检索、接入、归档，以及审计记录和专业审计详情入口 |
| 10 | 自动化 | 自动化运维 | `/automation` | 运维脚本、场景模板、作业、调度、审批与执行 |
| 11 | 主机运维 | 主机运维 | `/operations` | 主机操作、文件、会话、回放和主机访问授权 |
| 12 | 平台管理 | 系统管理 | `/system` | 用户、角色、平台权限和数据字典 |

## 2. 二级、三级菜单调整方案

| 一级模块 | 调整 |
|---|---|
| CMDB 资产 | 「资产中心」「云账号管理」「同步日志」分别改为「资产台账」「云账号」「资产同步记录」。沿用云账号到该账号同步记录的跳转和参数。 |
| 多云资源 | 将「计算」「容器资产」「云适配配置」三个单子项分组展开至二级。将「注册域名」并入「网络与安全」，与「DNS 解析」并列。跨厂商产品用通用名称，例如「云主机」「对象存储」「负载均衡」，保留 Redis、RDS、VPC 等识别成本低的术语。资源治理下使用「资源标签」「云资源归属拓扑」。任务区将云操作、云任务和资源变更命名具体化。 |
| 应用与业务 | 「应用管理」改为「应用列表」，「环境管理」改为「应用环境」。业务系统、应用拓扑与资源架构入口继续按当前工作流排列。 |
| 云成本治理 | 保留费用、账单、业务成本、效率和治理入口。将「账单与分摊」排在「业务系统成本」之前，「优化执行」改为「优化闭环」，覆盖建议、审批、执行、回滚、收益验证。保留「预算与治理配置」，覆盖预算、规则、业务量指标、数据质量与审计等页签。 |
| 持续交付 | 按流水线、发布工作台、发布审批、发布回滚、发布统计、CI/CD 平台接入排列。历史发布继续通过发布工作台的视图和原兼容地址访问。 |
| 容器平台 | 「集群管理」「节点管理」「Namespace管理」分别改为「集群」「节点」「命名空间」。「配置中心」改为「配置与密钥」。「Helm 发布」「Argo CD」「集群事件」统一规范写法。Pod、Deployment、Service、Ingress、ConfigMap、PV/PVC 等对象保留原生术语。 |
| 监控告警 | 常用的告警事件、告警规则、通知渠道紧跟监控总览。六个按对象划分的监控入口集中到三级「监控对象」。保留证书、看板、SLA 和监控数据源作为二级入口。 |
| 日志审计 | 「日志源管理」「审计日志」「日志配置」分别改为「日志源」「统一审计」「日志接入配置」。保留日志检索与归档的独立入口。 |
| 自动化运维 | 按脚本、模板、作业、计划、审批、执行排列。「作业工作台」「执行中心」分别改为「运维作业」「作业执行」。 |
| 主机运维 | 主机工作台与文件管理留在二级，在线会话、命令审计、登录审计、会话回放集中到「会话与审计」。授权与统计分别显示为「主机访问授权」「主机运维统计」。 |
| 系统管理 | 去掉「用户」「角色」「权限」的通用后缀。角色授权页与权限码目录保留各自入口，系统操作日志继续从统一审计进入。 |

建议树为 **12 个一级入口、75 个二级节点、45 个三级节点、110 个页面入口**，最大深度仍为三级。完整现状和建议树见附录 A、B，逐入口路径、路由标识、页面和权限见附录 C。

## 3. 重叠入口与模块边界

| 涉及模块 | 代码和页面现状 | 导航处理 |
|---|---|---|
| CMDB 资产 / 多云资源 | 台账与按云产品浏览共享一部分资产事实。云账号负责凭证、连接与采集，云厂商适配器负责厂商接入健康、账户覆盖和地域目录。 | 台账、云账号与同步记录留在 CMDB，产品资源、厂商适配器与云任务留在多云资源。保留隐藏的通用资源地址。 |
| 多云资源 / 主机运维 / 容器平台 | 云主机列表针对云实例生命周期。主机工作台针对 SSH、文件和会话授权。托管 Kubernetes 资产是厂商资产清单，容器平台看到的是实时集群及对象。 | 分别命名「云主机」「主机工作台」「托管 Kubernetes 资产」与「集群」。操作入口维持独立。 |
| 应用与业务 / 多云资源 / 持续交付 | 应用拓扑按应用读取环境及绑定，支持运行时绑定及三维视图；云资源拓扑按资源授权读取跨应用的云资产归属。交付读取应用与环境并管理流水线和版本。 | 「应用拓扑」和「云资源归属拓扑」保留。应用侧维护主数据和绑定，交付侧承接发布。 |
| 持续交付 / 自动化运维 | 两边都有审批和执行；发布审批绑定应用版本和发布流程，执行审批绑定脚本作业和目标。Argo CD 属于现有集群 GitOps 工作流。 | 明确「发布审批」「执行审批」「作业执行」的对象。保持两套权限和 Argo CD 原归属。 |
| 监控告警 / 日志审计 / 多云资源 | 告警事件供查看和处理告警。多云运营事件流与统一审计的聚合表共用后端事件服务，统一审计另外具备操作者、范围筛选、平台变更明细和主机会话回放入口。 | 双入口按事件排障与审计取证分别呈现，保留各自的入口上下文与专业详情。历史云监控地址已经重定向到监控模块。 |
| 云成本治理 / 多云资源 / 应用与业务 | 旧云成本地址已转到费用分析。费用分析、账单分摊、业务系统成本是同一成本事实的不同查询维度。业务系统主数据已经从成本页指向应用模块。 | 云成本入口收敛在云成本治理，资产页专注资源状态，应用模块负责业务主数据。 |
| 日志审计 / 主机运维 / 系统管理 | 统一审计是跨域索引，主机命令、登录、回放为专业工作流，`/system/audit-logs` 是平台操作及变更明细。旧按平台拆分的日志源地址已转到同一页的不同筛选。 | 保留历史书签和页内授权跳转。系统侧继续从统一审计进入平台操作明细，主机侧集中会话和审计。 |

## 4. 配置链路与受影响范围

| 类型 | 核对结果与后续改动 |
|---|---|
| 动态菜单 | 侧栏在运行时从 `router.getRoutes()` 下的根路由构造，读取 `hidden`、`title`、`icon`、`order`、`menuGroup` 及权限字段。云产品使用展示分组生成三级菜单，Kubernetes 的工作负载等有实际父路由。当前源码没有活动的后端下发菜单或动态注册入口。 |
| 权限菜单 | `DefaultLayout` 从当前用户的角色及权限数组递归过滤。管理员放行，普通角色按已有角色限制及任一权限精确命中。直接访问另由路由守卫检查，API 仍独立执行角色、权限和对象作用域校验。 |
| 数据库配置 | `/auth/me` 返回用户与权限码。数据库的 `roles`、`permissions`、`role_permissions` 支撑授权；未找到当前侧栏使用的数据库菜单表、接口或配置页面。系统中的「权限」页维护/展示授权信息，菜单改名不依赖该页。 |
| 统一菜单配置 | 建议在 `router/index.ts` 的路由元数据新增可选 `menuTitle`，由 `useMenus.ts` 优先取用；排序、分组继续复用既有字段与机制。因云资源通用页面和部分监控、日志及自动化页面直接读取 `route.meta.title`，菜单名称独立有助于保留页面标题、页签和业务文案。 |
| 公共组件 | `DefaultLayout.vue`、`MenuItemRenderer.vue` 负责侧栏、搜索与面包屑。建议统一使用菜单树的稳定节点标识与真实目标路径，树分组只展开，面包屑按树取祖先并使用可访问的真实路径。新版侧栏沿用当前图标、深色样式、递归组件和点击/折叠行为。 |
| 受影响页面 | 附录 C 覆盖全部 110 个入口。预计代码改动集中在 `router/index.ts`、`useMenus.ts`、`DefaultLayout.vue`、`MenuItemRenderer.vue` 和导航回归规格。旧 `MainLayout.vue`、`menuGenerator.ts` 没有当前主导航调用方，仅作排查参考。 |

相关实现：[路由和菜单元数据](../../frontend/src/router/index.ts)、[菜单生成](../../frontend/src/composables/useMenus.ts)、[侧栏和搜索](../../frontend/src/layouts/DefaultLayout.vue)、[递归菜单](../../frontend/src/components/MenuItemRenderer.vue)、[授权函数](../../frontend/src/composables/usePermission.ts)、[用户资料 API](../../backend/app/api/auth.py)、[默认角色与权限](../../backend/app/database/init_default_data.py)、[角色权限模型](../../backend/app/models/role.py)。

## 5. 风险、基线与回滚

| 等级 | 发现 | 实施约束与验收 |
|---|---|---|
| 高 | 主机运维中，路由使用 `ops:file_manage`、`ops:terminal_connect`、`ops:windows_manage`、`ops:session_manage`、`ops:audit_read`，默认角色的同类权限码使用三段冒号形式。以初始化默认集模拟，运维角色可见主机工作台与运维统计，但缺少多个专业子项。授权 API 按 resource/action 两字段校验，与前端的字符串比较路径不同。 | 本次保留原始权限字符串和有效叶节点集合。单独记录这个既有差异，以相同角色和权限样本比较，实际角色枚举以 `/auth/me` 为准。 |
| 高 | 云账号、同步记录与云厂商适配器的部分列表接口带管理员级别限制，侧栏仅按相应的权限码展示。普通角色在持有相应码时可能看到入口但收到 API 403。持续交付当前 5 个叶节点对已登录角色可见，其 API 另按应用范围和操作角色限制。 | 明确区分菜单可见、路由可达、API 可访问三个结果。保留现有鉴权与作用域。阶段三记录已有 403，拦住新增 403。 |
| 中 | 权限过滤会保留无权限标记且子项过滤后为空的分组。渲染器会把这些分组渲染成可点击项，可能跳转到分组路径、默认页或空内容。 | 在叶节点过滤完成后移除空分组；有效页面授权集合完全一致。管理员页面入口数量保持 110。 |
| 中 | `应用与业务` 分组与应用列表复用同一个 `/applications` 菜单索引。侧栏点击、路由反查与面包屑标题容易混淆。虚拟分组也不在路由路径段中。 | 分组与叶节点使用唯一且稳定的菜单标识，应用列表导航目标保持 `/applications`。新增展示分组不可导航，导航状态按现有 URL 恢复。 |
| 中 | 刷新会从会话存储恢复用户权限，活动项来自路径。任意手动展开状态目前未单独持久化。旧地址可能附带业务上下文。整站未知路由回落总览，也容易遮掩跳错路径。 | 在真实浏览器回归刷新后的当前分支、活动项、折叠和搜索。逐条核对目标组件与 `route.name`，并比较旧重定向原有的 query/hash 行为。 |
| 低 | 菜单更名会影响按旧词搜索。 | 常用旧名称可作为集中检索别名，使用同一可见叶节点过滤。检查「交付中心」「FinOps」「K8s」及旧页面路径均可检索到对应的可见入口。 |

权限和重叠证据：[云账号 API](../../backend/app/api/accounts.py)、[同步日志 API](../../backend/app/api/sync_tasks.py)、[多云资源 API](../../backend/app/api/cloud_resource_center.py)、[持续交付 API](../../backend/app/api/cicd_and_release.py)、[主机权限初始化](../../backend/app/database/init_default_data.py#L64)、[权限计算服务](../../backend/app/services/rbac_service.py)、[会话恢复](../../frontend/src/stores/auth.js)、[统一审计](../../frontend/src/views/log-center/Audit.vue)。

回滚以导航为独立变更单元。实施前存档当前前端发布入口、静态资源、文件指纹和菜单/路由快照；源码用独立提交回退。正式环境若出现新增不可达或角色异常，按既有 UI 发布流程原子恢复上一版入口并保留前后两个版本的静态资源。回滚后复查总览、菜单、登录、静态资源、健康接口与普通角色样本。该方案无需数据库回滚。

## 6. 验证结果与阶段三计划

当前阶段以实际路由配置、菜单过滤函数及内存路由守卫验证静态基线。建议树只在审计模型中计算，浏览器、真实账号、API 端到端和发布回滚验收属于实施后的阶段三。

| 样本 | 一级入口 当前 → 建议 | 合法页面入口 | 当前空分组 | 建议空分组 |
|---|---:|---:|---:|---:|
| 管理员 | 12 → 12 | 110 | 0 | 0 |
| 运维 | 12 → 12 | 102 | 0 | 0 |
| 开发 | 12 → 10 | 86 | 3 | 0 |
| 只读 | 12 → 9 | 79 | 4 | 0 |
| 无权限码自定义角色 | 11 → 1 | 5 | 17 | 0 |
| 仅云资源查看 | 11 → 4 | 27 | 8 | 0 |
| 仅 Kubernetes 读取 | 11 → 2 | 30 | 16 | 0 |

已在内存路由执行 76 个有无授权账号与直链组合，包括当前 5 种登录身份在 15 条代表路由上的可达性、拒绝回落以及游客登录跳转。建议树复核了 7 组样本的有效页面路径集合，均与基线相同。浏览器阶段按以下矩阵回归。

1. 管理员展开全部分组，逐个验证 110 个菜单入口、最终路径与路由名，确认可见页面集合与附录 C 一致，并验证总览入口和页面行为。
2. 采用运维、开发、只读及至少一组最小权限样本，分别比较侧栏、菜单搜索、直链与页面 API 的有权和无权结果。用线上用户资料核对默认角色是否经过定制。
3. 检查桌面和窄屏的折叠、展开、活动项、Ctrl/Cmd+K 搜索、面包屑、浏览器前进后退，以及直接刷新三级链接时活动路径的恢复。
4. 检查旧书签携带的资源、集群、命名空间、应用、账期等参数，以及发布历史、旧日志源和自动化视图的重定向最终地址。对比 protected 路由的元数据及页面组件，记录基线已有的异常。
5. 验证典型页面加载（资产台账、云主机、应用拓扑、流水线、Pod、告警、审计、作业和权限）。按正式发布流程验证健康、静态资源和回退产物。

## 实施交付记录

正式前端版本为 `navigation-ia-20261119`。实装树与附录 B 的名称、顺序、层级、图标和页面地址一致。一级入口仍为 12 个，管理员的 110 个叶节点和 32 条兼容跳转逐一对应原路由。发布前备份上一版 `application-topology-3d-20261119` 的入口和文件指纹，发布资产按内容指纹复核。总览路由记录和守卫均与基线一致，页面继续显示「平台运营总览」。

| 修改文件 | 本次范围 |
|---|---|
| [router/index.ts](../../frontend/src/router/index.ts) | 集中配置菜单名称、搜索别名、排序和展示分组 |
| [useMenus.ts](../../frontend/src/composables/useMenus.ts) | 统一菜单生成和权限过滤，裁剪空分组，计算活动路径 |
| [MenuItemRenderer.vue](../../frontend/src/components/MenuItemRenderer.vue) | 统一递归渲染，将树节点索引和实际导航地址独立处理 |
| [DefaultLayout.vue](../../frontend/src/layouts/DefaultLayout.vue) | 根据同一菜单树生成搜索、面包屑与当前分支，按 URL 恢复选中及展开状态 |

源代码核对通过 110 个入口、32 条跳转、7 组权限样本及重复菜单索引检查。候选版和正式版分别通过 Playwright 验收，覆盖游客登录跳转、管理员与 6 组普通角色权限样本、三级菜单刷新、面包屑、旧名称和层级搜索、前进后退、无权直链回落、桌面和窄屏折叠交互。角色资料及业务响应使用模拟数据。正式站另校验 16 个 HTTP 入口、284 份静态资源、API 就绪状态和游客认证响应。既有权限码差异见第 5 节。

构建在项目资源限制内分开执行打包和资源压缩，沿用原浏览器目标；发布的是经过两次浏览器验证的压缩后产物。

[路由及权限校验](../../output/releases/navigation-ia-20261119/routes-and-permissions.json) · [正式浏览器回归](../../output/releases/navigation-ia-20261119/production-browser.json) · [发布记录](../../output/releases/navigation-ia-20261119/release.json) · [发布与回退脚本](../../output/releases/navigation-ia-20261119/release.py)

[管理员多云资源截图](../../output/playwright/navigation-ia/admin-cloud.png) · [只读角色监控告警截图](../../output/playwright/navigation-ia/viewer-monitoring.png)

## 附录 A · 当前完整菜单树

管理员可见上限。缩进表示侧栏层级，方括号内为页面地址。

```text
• 平台运营总览  [/dashboard]
• CMDB
  - 资产中心  [/cmdb/assets]
  - 云账号管理  [/cmdb/accounts]
  - 同步日志  [/cmdb/sync-tasks]
• 云资源
  - 云资源概览  [/cloud-resource-center/overview]
  - 计算
    - ECS / CVM  [/cloud-resource-center/ecs]
  - 数据服务
    - RDS  [/cloud-resource-center/rds]
    - Redis  [/cloud-resource-center/redis]
  - 网络与安全
    - SLB / CLB  [/cloud-resource-center/lb]
    - VPC  [/cloud-resource-center/vpc]
    - EIP  [/cloud-resource-center/eip]
    - DNS  [/cloud-resource-center/dns]
    - 安全组  [/cloud-resource-center/security-groups]
  - 存储
    - OSS / COS  [/cloud-resource-center/oss]
    - 云盘  [/cloud-resource-center/disks]
    - 快照  [/cloud-resource-center/snapshots]
    - 镜像  [/cloud-resource-center/images]
  - 容器资产
    - K8s 集群资产  [/cloud-resource-center/kubernetes]
  - 域名列表  [/cloud-resource-center/domains]
  - 资源治理
    - 标签管理  [/cloud-resource-center/tags]
    - 资源关系拓扑  [/cloud-resource-center/topology]
  - 任务与变更
    - 操作记录  [/cloud-resource-center/operations]
    - 异步任务  [/cloud-resource-center/tasks]
    - 资源变更历史  [/cloud-resource-center/history]
    - 运营事件流  [/cloud-resource-center/events]
  - 云适配配置
    - 云适配器  [/cloud-resource-center/providers]
• 应用与业务
  - 业务系统  [/applications/business-systems]
  - 应用管理  [/applications]
  - 环境管理  [/applications/environments]
  - 应用拓扑  [/applications/topology]
  - 资源架构与归属  [/applications/architecture]
• FinOps 云成本
  - 成本总览  [/finops/overview]
  - 费用分析  [/finops/cost-analysis]
  - 业务系统成本  [/finops/business-costs]
  - 账单与分摊  [/finops/billing]
  - 资源效率  [/finops/efficiency]
  - 优化执行  [/finops/optimization]
  - 预算与治理配置  [/finops/governance]
• 交付中心
  - CI平台管理  [/cicd/platforms]
  - 流水线管理  [/cicd/pipelines]
  - 发布工作台  [/cicd/releases]
  - 审批管理  [/cicd/approvals]
  - 回滚管理  [/cicd/rollback]
  - 发布统计  [/cicd/statistics]
• 容器平台
  - Kubernetes概览  [/kubernetes/overview]
  - 集群管理  [/kubernetes/clusters]
  - 节点管理  [/kubernetes/nodes]
  - Namespace管理  [/kubernetes/namespaces]
  - 工作负载
    - Pod  [/kubernetes/workloads/pods]
    - Deployment  [/kubernetes/workloads/deployments]
    - StatefulSet  [/kubernetes/workloads/statefulsets]
    - DaemonSet  [/kubernetes/workloads/daemonsets]
    - ReplicaSet  [/kubernetes/workloads/replicasets]
    - Job  [/kubernetes/workloads/jobs]
    - CronJob  [/kubernetes/workloads/cronjobs]
  - 网络
    - Service  [/kubernetes/network/services]
    - Endpoints  [/kubernetes/network/endpoints]
    - EndpointSlice  [/kubernetes/network/endpointslices]
    - Ingress  [/kubernetes/network/ingresses]
    - NetworkPolicy  [/kubernetes/network/networkpolicies]
  - 存储
    - PV  [/kubernetes/storage/persistentvolumes]
    - PVC  [/kubernetes/storage/persistentvolumeclaims]
    - StorageClass  [/kubernetes/storage/storageclasses]
  - 配置中心
    - ConfigMap  [/kubernetes/configuration/configmaps]
    - Secret  [/kubernetes/configuration/secrets]
  - Helm Releases  [/kubernetes/helm]
  - ArgoCD  [/kubernetes/argocd]
  - Events  [/kubernetes/events]
  - 资源发现与同步  [/kubernetes/discovery]
  - 访问授权  [/kubernetes/access-grants]
  - 终端审计  [/kubernetes/exec-audit]
• 监控与告警
  - 监控总览  [/monitoring/overview]
  - 主机监控  [/monitoring/hosts]
  - Kubernetes监控  [/monitoring/kubernetes]
  - 应用监控  [/monitoring/applications]
  - 数据库监控  [/monitoring/databases]
  - 中间件监控  [/monitoring/middleware]
  - 自定义监控  [/monitoring/custom]
  - 域名 SSL 证书  [/monitoring/certificates]
  - Dashboard  [/monitoring/dashboards]
  - 告警中心  [/monitoring/alerts]
  - 告警规则  [/monitoring/alert-rules]
  - 通知渠道  [/monitoring/notifications]
  - SLA统计  [/monitoring/sla]
  - 监控设置  [/monitoring/settings]
• 日志与审计
  - 日志概览  [/log-center/overview]
  - 日志检索  [/log-center/search]
  - 日志源管理  [/log-center/sources]
  - 审计日志  [/log-center/audit]
  - 日志归档  [/log-center/archives]
  - 日志配置  [/log-center/settings]
• 自动化
  - 自动化概览  [/automation/overview]
  - 脚本库  [/automation/scripts]
  - 作业工作台  [/automation/jobs]
  - 场景模板  [/automation/templates]
  - 调度计划  [/automation/schedules]
  - 执行中心  [/automation/executions]
  - 执行审批  [/automation/approvals]
• 主机运维
  - 主机工作台  [/operations/resources]
  - 文件管理  [/operations/files]
  - 命令审计  [/operations/command-audit]
  - 登录审计  [/operations/login-audit]
  - 会话管理  [/operations/sessions]
  - 会话回放  [/operations/replay]
  - 权限授权  [/operations/permissions]
  - 运维统计  [/operations/statistics]
• 平台管理
  - 用户管理  [/system/users]
  - 角色管理  [/system/roles]
  - 权限管理  [/system/permissions]
  - 数据字典  [/system/dictionaries]
```

## 附录 B · 建议完整菜单树

同一页面在前后菜单树按地址对应。当前管理员的所有页面入口均在建议树中。

```text
• 平台运营总览  [/dashboard]
• CMDB 资产
  - 资产台账  [/cmdb/assets]
  - 云账号  [/cmdb/accounts]
  - 资产同步记录  [/cmdb/sync-tasks]
• 多云资源
  - 云资源概览  [/cloud-resource-center/overview]
  - 云主机  [/cloud-resource-center/ecs]
  - 数据服务
    - 云数据库（RDS）  [/cloud-resource-center/rds]
    - Redis  [/cloud-resource-center/redis]
  - 网络与安全
    - 虚拟私有云（VPC）  [/cloud-resource-center/vpc]
    - 弹性公网 IP  [/cloud-resource-center/eip]
    - 安全组  [/cloud-resource-center/security-groups]
    - 负载均衡  [/cloud-resource-center/lb]
    - DNS 解析  [/cloud-resource-center/dns]
    - 注册域名  [/cloud-resource-center/domains]
  - 存储
    - 对象存储  [/cloud-resource-center/oss]
    - 云盘  [/cloud-resource-center/disks]
    - 快照  [/cloud-resource-center/snapshots]
    - 镜像  [/cloud-resource-center/images]
  - 托管 Kubernetes 资产  [/cloud-resource-center/kubernetes]
  - 资源治理
    - 资源标签  [/cloud-resource-center/tags]
    - 云资源归属拓扑  [/cloud-resource-center/topology]
  - 任务与变更
    - 云资源操作记录  [/cloud-resource-center/operations]
    - 云资源任务  [/cloud-resource-center/tasks]
    - 资源变更记录  [/cloud-resource-center/history]
    - 运营事件流  [/cloud-resource-center/events]
  - 云厂商适配器  [/cloud-resource-center/providers]
• 应用与业务
  - 业务系统  [/applications/business-systems]
  - 应用列表  [/applications]
  - 应用环境  [/applications/environments]
  - 应用拓扑  [/applications/topology]
  - 资源架构与归属  [/applications/architecture]
• 云成本治理
  - 成本总览  [/finops/overview]
  - 费用分析  [/finops/cost-analysis]
  - 账单与分摊  [/finops/billing]
  - 业务系统成本  [/finops/business-costs]
  - 资源效率  [/finops/efficiency]
  - 优化闭环  [/finops/optimization]
  - 预算与治理配置  [/finops/governance]
• 持续交付
  - 流水线  [/cicd/pipelines]
  - 发布工作台  [/cicd/releases]
  - 发布审批  [/cicd/approvals]
  - 发布回滚  [/cicd/rollback]
  - 发布统计  [/cicd/statistics]
  - CI/CD 平台接入  [/cicd/platforms]
• 容器平台
  - Kubernetes 概览  [/kubernetes/overview]
  - 集群  [/kubernetes/clusters]
  - 节点  [/kubernetes/nodes]
  - 命名空间  [/kubernetes/namespaces]
  - 工作负载
    - Pod  [/kubernetes/workloads/pods]
    - Deployment  [/kubernetes/workloads/deployments]
    - StatefulSet  [/kubernetes/workloads/statefulsets]
    - DaemonSet  [/kubernetes/workloads/daemonsets]
    - ReplicaSet  [/kubernetes/workloads/replicasets]
    - Job  [/kubernetes/workloads/jobs]
    - CronJob  [/kubernetes/workloads/cronjobs]
  - 网络
    - Service  [/kubernetes/network/services]
    - Endpoints  [/kubernetes/network/endpoints]
    - EndpointSlice  [/kubernetes/network/endpointslices]
    - Ingress  [/kubernetes/network/ingresses]
    - NetworkPolicy  [/kubernetes/network/networkpolicies]
  - 存储
    - PV  [/kubernetes/storage/persistentvolumes]
    - PVC  [/kubernetes/storage/persistentvolumeclaims]
    - StorageClass  [/kubernetes/storage/storageclasses]
  - 配置与密钥
    - ConfigMap  [/kubernetes/configuration/configmaps]
    - Secret  [/kubernetes/configuration/secrets]
  - Helm 发布  [/kubernetes/helm]
  - Argo CD  [/kubernetes/argocd]
  - 集群事件  [/kubernetes/events]
  - 资源发现与同步  [/kubernetes/discovery]
  - 集群访问授权  [/kubernetes/access-grants]
  - 容器终端审计  [/kubernetes/exec-audit]
• 监控告警
  - 监控总览  [/monitoring/overview]
  - 告警事件  [/monitoring/alerts]
  - 告警规则  [/monitoring/alert-rules]
  - 通知渠道  [/monitoring/notifications]
  - 监控对象
    - 主机监控  [/monitoring/hosts]
    - Kubernetes 监控  [/monitoring/kubernetes]
    - 应用监控  [/monitoring/applications]
    - 数据库监控  [/monitoring/databases]
    - 中间件监控  [/monitoring/middleware]
    - 自定义监控  [/monitoring/custom]
  - 域名 SSL 证书  [/monitoring/certificates]
  - 监控看板  [/monitoring/dashboards]
  - SLA 统计  [/monitoring/sla]
  - 监控数据源  [/monitoring/settings]
• 日志审计
  - 日志概览  [/log-center/overview]
  - 日志检索  [/log-center/search]
  - 日志源  [/log-center/sources]
  - 统一审计  [/log-center/audit]
  - 日志归档  [/log-center/archives]
  - 日志接入配置  [/log-center/settings]
• 自动化运维
  - 自动化概览  [/automation/overview]
  - 脚本库  [/automation/scripts]
  - 场景模板  [/automation/templates]
  - 运维作业  [/automation/jobs]
  - 调度计划  [/automation/schedules]
  - 执行审批  [/automation/approvals]
  - 作业执行  [/automation/executions]
• 主机运维
  - 主机工作台  [/operations/resources]
  - 文件管理  [/operations/files]
  - 会话与审计
    - 在线会话  [/operations/sessions]
    - 命令审计  [/operations/command-audit]
    - 登录审计  [/operations/login-audit]
    - 会话回放  [/operations/replay]
  - 主机运维统计  [/operations/statistics]
  - 主机访问授权  [/operations/permissions]
• 系统管理
  - 用户  [/system/users]
  - 角色  [/system/roles]
  - 权限  [/system/permissions]
  - 数据字典  [/system/dictionaries]
```

## 附录 C · 当前菜单和页面对应表

权限列为路由侧的原始权限码，同一条多个权限按已有任一匹配计算。另列路由角色限定。短横线表示该导航条件未单独配置。

### 平台运营总览

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 平台运营总览 | `/dashboard` | `Dashboard` | [Dashboard.vue](../../frontend/src/views/Dashboard.vue) | `dashboard:view` |

### CMDB

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 资产中心 | `/cmdb/assets` | `Assets` | [cmdb/Assets.vue](../../frontend/src/views/cmdb/Assets.vue) | `cloud_resource:view` |
| 云账号管理 | `/cmdb/accounts` | `Accounts` | [cmdb/Accounts.vue](../../frontend/src/views/cmdb/Accounts.vue) | `cloud_provider:manage` |
| 同步日志 | `/cmdb/sync-tasks` | `SyncTasks` | [cmdb/SyncTasks.vue](../../frontend/src/views/cmdb/SyncTasks.vue) | `cloud_resource:view` |

### 云资源

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 云资源概览 | `/cloud-resource-center/overview` | `CloudResourceOverview` | [cloud-resource-center/Overview.vue](../../frontend/src/views/cloud-resource-center/Overview.vue) | `cloud_resource:view` |
| 计算 / ECS / CVM | `/cloud-resource-center/ecs` | `CloudEcs` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 数据服务 / RDS | `/cloud-resource-center/rds` | `CloudRds` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 数据服务 / Redis | `/cloud-resource-center/redis` | `CloudRedis` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 网络与安全 / SLB / CLB | `/cloud-resource-center/lb` | `CloudLb` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 网络与安全 / VPC | `/cloud-resource-center/vpc` | `CloudVpc` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 网络与安全 / EIP | `/cloud-resource-center/eip` | `CloudEip` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 网络与安全 / DNS | `/cloud-resource-center/dns` | `CloudDns` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 网络与安全 / 安全组 | `/cloud-resource-center/security-groups` | `CloudSecurityGroups` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 存储 / OSS / COS | `/cloud-resource-center/oss` | `CloudOss` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 存储 / 云盘 | `/cloud-resource-center/disks` | `CloudDisks` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 存储 / 快照 | `/cloud-resource-center/snapshots` | `CloudSnapshots` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 存储 / 镜像 | `/cloud-resource-center/images` | `CloudImages` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 容器资产 / K8s 集群资产 | `/cloud-resource-center/kubernetes` | `CloudKubernetes` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| 域名列表 | `/cloud-resource-center/domains` | `CloudDomains` | [cloud-resource-center/Domains.vue](../../frontend/src/views/cloud-resource-center/Domains.vue) | `cloud_resource:view` |
| 资源治理 / 标签管理 | `/cloud-resource-center/tags` | `CloudTags` | [cloud-resource-center/Tags.vue](../../frontend/src/views/cloud-resource-center/Tags.vue) | `cloud_resource:tag` |
| 资源治理 / 资源关系拓扑 | `/cloud-resource-center/topology` | `CloudTopology` | [cloud-resource-center/Topology.vue](../../frontend/src/views/cloud-resource-center/Topology.vue) | `cloud_resource:view` |
| 任务与变更 / 操作记录 | `/cloud-resource-center/operations` | `CloudOperations` | [cloud-resource-center/Operations.vue](../../frontend/src/views/cloud-resource-center/Operations.vue) | `cloud_resource:view` |
| 任务与变更 / 异步任务 | `/cloud-resource-center/tasks` | `CloudTasks` | [cloud-resource-center/Tasks.vue](../../frontend/src/views/cloud-resource-center/Tasks.vue) | `cloud_task:manage` |
| 任务与变更 / 资源变更历史 | `/cloud-resource-center/history` | `CloudHistory` | [cloud-resource-center/History.vue](../../frontend/src/views/cloud-resource-center/History.vue) | `cloud_resource:view` |
| 任务与变更 / 运营事件流 | `/cloud-resource-center/events` | `CloudEvents` | [cloud-resource-center/Events.vue](../../frontend/src/views/cloud-resource-center/Events.vue) | `cloud_resource:view` |
| 云适配配置 / 云适配器 | `/cloud-resource-center/providers` | `CloudProviders` | [cloud-resource-center/Providers.vue](../../frontend/src/views/cloud-resource-center/Providers.vue) | `cloud_provider:manage` |

### 应用与业务

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 业务系统 | `/applications/business-systems` | `BusinessSystems` | [applications/BusinessSystems.vue](../../frontend/src/views/applications/BusinessSystems.vue) | `app:read` |
| 应用管理 | `/applications` | `Applications` | [applications/ApplicationList.vue](../../frontend/src/views/applications/ApplicationList.vue) | `app:read` |
| 环境管理 | `/applications/environments` | `Environments` | [applications/Environments.vue](../../frontend/src/views/applications/Environments.vue) | `app:read` |
| 应用拓扑 | `/applications/topology` | `Topology` | [applications/Topology.vue](../../frontend/src/views/applications/Topology.vue) | `app:read` |
| 资源架构与归属 | `/applications/architecture` | `ApplicationArchitecture` | [applications/Architecture.vue](../../frontend/src/views/applications/Architecture.vue) | `app:read` |

### FinOps 云成本

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 成本总览 | `/finops/overview` | `FinOpsOverview` | [finops/Overview.vue](../../frontend/src/views/finops/Overview.vue) | `finops:overview` |
| 费用分析 | `/finops/cost-analysis` | `FinOpsCostAnalysis` | [finops/CostAnalysis.vue](../../frontend/src/views/finops/CostAnalysis.vue) | `finops:cost_read` |
| 业务系统成本 | `/finops/business-costs` | `FinOpsBusinessCosts` | [finops/BusinessCosts.vue](../../frontend/src/views/finops/BusinessCosts.vue) | `finops:cost_read` |
| 账单与分摊 | `/finops/billing` | `FinOpsBilling` | [finops/Billing.vue](../../frontend/src/views/finops/Billing.vue) | `finops:cost_read` |
| 资源效率 | `/finops/efficiency` | `FinOpsEfficiency` | [finops/Efficiency.vue](../../frontend/src/views/finops/Efficiency.vue) | `finops:recommendation_read` |
| 优化执行 | `/finops/optimization` | `FinOpsOptimization` | [finops/Optimization.vue](../../frontend/src/views/finops/Optimization.vue) | `finops:recommendation_read` |
| 预算与治理配置 | `/finops/governance` | `FinOpsGovernance` | [finops/Governance.vue](../../frontend/src/views/finops/Governance.vue) | `finops:governance_manage` |

### 交付中心

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| CI平台管理 | `/cicd/platforms` | `CIPlatforms` | [cicd/Platforms.vue](../../frontend/src/views/cicd/Platforms.vue) | 角色 `admin` / `operator` |
| 流水线管理 | `/cicd/pipelines` | `Pipelines` | [cicd/Pipelines.vue](../../frontend/src/views/cicd/Pipelines.vue) | 已登录 |
| 发布工作台 | `/cicd/releases` | `Releases` | [cicd/Releases.vue](../../frontend/src/views/cicd/Releases.vue) | 已登录 |
| 审批管理 | `/cicd/approvals` | `Approvals` | [cicd/Approvals.vue](../../frontend/src/views/cicd/Approvals.vue) | 已登录 |
| 回滚管理 | `/cicd/rollback` | `Rollback` | [cicd/Rollback.vue](../../frontend/src/views/cicd/Rollback.vue) | 已登录 |
| 发布统计 | `/cicd/statistics` | `Statistics` | [cicd/Statistics.vue](../../frontend/src/views/cicd/Statistics.vue) | 已登录 |

### 容器平台

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| Kubernetes概览 | `/kubernetes/overview` | `K8sOverview` | [kubernetes/KubernetesOverview.vue](../../frontend/src/views/kubernetes/KubernetesOverview.vue) | `k8s:read` |
| 集群管理 | `/kubernetes/clusters` | `Clusters` | [kubernetes/Clusters.vue](../../frontend/src/views/kubernetes/Clusters.vue) | `k8s:read` |
| 节点管理 | `/kubernetes/nodes` | `K8sNodes` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| Namespace管理 | `/kubernetes/namespaces` | `Namespaces` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / Pod | `/kubernetes/workloads/pods` | `K8sPods` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / Deployment | `/kubernetes/workloads/deployments` | `K8sDeployments` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / StatefulSet | `/kubernetes/workloads/statefulsets` | `K8sStatefulSets` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / DaemonSet | `/kubernetes/workloads/daemonsets` | `K8sDaemonSets` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / ReplicaSet | `/kubernetes/workloads/replicasets` | `K8sReplicaSets` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / Job | `/kubernetes/workloads/jobs` | `K8sJobs` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 工作负载 / CronJob | `/kubernetes/workloads/cronjobs` | `K8sCronJobs` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 网络 / Service | `/kubernetes/network/services` | `K8sServices` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 网络 / Endpoints | `/kubernetes/network/endpoints` | `K8sEndpoints` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 网络 / EndpointSlice | `/kubernetes/network/endpointslices` | `K8sEndpointSlices` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 网络 / Ingress | `/kubernetes/network/ingresses` | `K8sIngresses` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 网络 / NetworkPolicy | `/kubernetes/network/networkpolicies` | `K8sNetworkPolicies` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 存储 / PV | `/kubernetes/storage/persistentvolumes` | `K8sPVs` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 存储 / PVC | `/kubernetes/storage/persistentvolumeclaims` | `K8sPVCs` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 存储 / StorageClass | `/kubernetes/storage/storageclasses` | `K8sStorageClasses` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 配置中心 / ConfigMap | `/kubernetes/configuration/configmaps` | `K8sConfigMaps` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 配置中心 / Secret | `/kubernetes/configuration/secrets` | `K8sSecrets` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| Helm Releases | `/kubernetes/helm` | `Helm` | [kubernetes/KubernetesHelm.vue](../../frontend/src/views/kubernetes/KubernetesHelm.vue) | `k8s:read` |
| ArgoCD | `/kubernetes/argocd` | `ArgoCD` | [kubernetes/KubernetesArgoCD.vue](../../frontend/src/views/kubernetes/KubernetesArgoCD.vue) | `k8s:read` |
| Events | `/kubernetes/events` | `K8sEvents` | [kubernetes/KubernetesResourceExplorer.vue](../../frontend/src/views/kubernetes/KubernetesResourceExplorer.vue) | `k8s:read` |
| 资源发现与同步 | `/kubernetes/discovery` | `K8sDiscovery` | [kubernetes/KubernetesDiscovery.vue](../../frontend/src/views/kubernetes/KubernetesDiscovery.vue) | `k8s:read` |
| 访问授权 | `/kubernetes/access-grants` | `K8sAccessGrants` | [kubernetes/KubernetesAccessGrants.vue](../../frontend/src/views/kubernetes/KubernetesAccessGrants.vue) | `k8s:scope_manage` |
| 终端审计 | `/kubernetes/exec-audit` | `K8sExecAudit` | [kubernetes/KubernetesExecAudit.vue](../../frontend/src/views/kubernetes/KubernetesExecAudit.vue) | `k8s:exec_audit` |

### 监控与告警

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 监控总览 | `/monitoring/overview` | `MonitoringOverview` | [monitoring/Overview.vue](../../frontend/src/views/monitoring/Overview.vue) | `monitor:view` |
| 主机监控 | `/monitoring/hosts` | `MonitoringHosts` | [monitoring/Objects.vue](../../frontend/src/views/monitoring/Objects.vue) | `monitor:view` |
| Kubernetes监控 | `/monitoring/kubernetes` | `MonitoringKubernetes` | [monitoring/Objects.vue](../../frontend/src/views/monitoring/Objects.vue) | `monitor:view` |
| 应用监控 | `/monitoring/applications` | `MonitoringApplications` | [monitoring/Objects.vue](../../frontend/src/views/monitoring/Objects.vue) | `monitor:view` |
| 数据库监控 | `/monitoring/databases` | `MonitoringDatabases` | [monitoring/Targets.vue](../../frontend/src/views/monitoring/Targets.vue) | `monitor:view` |
| 中间件监控 | `/monitoring/middleware` | `MonitoringMiddleware` | [monitoring/Targets.vue](../../frontend/src/views/monitoring/Targets.vue) | `monitor:view` |
| 自定义监控 | `/monitoring/custom` | `MonitoringCustom` | [monitoring/Targets.vue](../../frontend/src/views/monitoring/Targets.vue) | `monitor:view` |
| 域名 SSL 证书 | `/monitoring/certificates` | `MonitoringCertificates` | [monitoring/Certificates.vue](../../frontend/src/views/monitoring/Certificates.vue) | `monitor:view` |
| Dashboard | `/monitoring/dashboards` | `MonitoringDashboards` | [monitoring/Dashboards.vue](../../frontend/src/views/monitoring/Dashboards.vue) | `dashboard:view` |
| 告警中心 | `/monitoring/alerts` | `MonitoringAlerts` | [monitoring/Alerts.vue](../../frontend/src/views/monitoring/Alerts.vue) | `alert:view` |
| 告警规则 | `/monitoring/alert-rules` | `MonitoringAlertRules` | [monitoring/AlertRules.vue](../../frontend/src/views/monitoring/AlertRules.vue) | `alert:view` |
| 通知渠道 | `/monitoring/notifications` | `MonitoringNotifications` | [monitoring/Notifications.vue](../../frontend/src/views/monitoring/Notifications.vue) | `notification:manage` |
| SLA统计 | `/monitoring/sla` | `MonitoringSla` | [monitoring/Sla.vue](../../frontend/src/views/monitoring/Sla.vue) | `sla:view` |
| 监控设置 | `/monitoring/settings` | `MonitoringSettings` | [monitoring/Settings.vue](../../frontend/src/views/monitoring/Settings.vue) | `monitor:edit` |

### 日志与审计

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 日志概览 | `/log-center/overview` | `LogOverview` | [log-center/Overview.vue](../../frontend/src/views/log-center/Overview.vue) | `log:view` |
| 日志检索 | `/log-center/search` | `LogSearch` | [log-center/Search.vue](../../frontend/src/views/log-center/Search.vue) | `log:view` |
| 日志源管理 | `/log-center/sources` | `LogSources` | [log-center/Sources.vue](../../frontend/src/views/log-center/Sources.vue) | `log:view` |
| 审计日志 | `/log-center/audit` | `UnifiedAuditLogs` | [log-center/Audit.vue](../../frontend/src/views/log-center/Audit.vue) | `cloud_resource:view`, `audit:read`, `ops:audit_read` |
| 日志归档 | `/log-center/archives` | `LogArchives` | [log-center/Archives.vue](../../frontend/src/views/log-center/Archives.vue) | `log_archive:manage` |
| 日志配置 | `/log-center/settings` | `LogSettings` | [log-center/Settings.vue](../../frontend/src/views/log-center/Settings.vue) | `log_provider:manage` |

### 自动化

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 自动化概览 | `/automation/overview` | `AutomationOverview` | [automation/Overview.vue](../../frontend/src/views/automation/Overview.vue) | `automation:view` |
| 脚本库 | `/automation/scripts` | `AutomationScripts` | [automation/Scripts.vue](../../frontend/src/views/automation/Scripts.vue) | `automation_script:view` |
| 作业工作台 | `/automation/jobs` | `AutomationJobs` | [automation/Jobs.vue](../../frontend/src/views/automation/Jobs.vue) | `automation_job:view` |
| 场景模板 | `/automation/templates` | `AutomationTemplates` | [automation/Templates.vue](../../frontend/src/views/automation/Templates.vue) | `automation_template:view` |
| 调度计划 | `/automation/schedules` | `AutomationSchedules` | [automation/Schedules.vue](../../frontend/src/views/automation/Schedules.vue) | `automation_schedule:view` |
| 执行中心 | `/automation/executions` | `AutomationExecutions` | [automation/Executions.vue](../../frontend/src/views/automation/Executions.vue) | `automation_execution:view` |
| 执行审批 | `/automation/approvals` | `AutomationApprovals` | [automation/Approvals.vue](../../frontend/src/views/automation/Approvals.vue) | `automation_approval:manage` |

### 主机运维

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 主机工作台 | `/operations/resources` | `OpsResources` | [operations/ServerResources.vue](../../frontend/src/views/operations/ServerResources.vue) | `ops:read` |
| 文件管理 | `/operations/files` | `OpsFiles` | [operations/FileManager.vue](../../frontend/src/views/operations/FileManager.vue) | `ops:file_manage` |
| 命令审计 | `/operations/command-audit` | `OpsCommandAudit` | [operations/CommandAudit.vue](../../frontend/src/views/operations/CommandAudit.vue) | `ops:audit_read` |
| 登录审计 | `/operations/login-audit` | `OpsLoginAudit` | [operations/LoginAudit.vue](../../frontend/src/views/operations/LoginAudit.vue) | `ops:audit_read` |
| 会话管理 | `/operations/sessions` | `OpsSessions` | [operations/SessionManagement.vue](../../frontend/src/views/operations/SessionManagement.vue) | `ops:session_manage` |
| 会话回放 | `/operations/replay` | `OpsReplay` | [operations/SessionReplay.vue](../../frontend/src/views/operations/SessionReplay.vue) | `ops:audit_read` |
| 权限授权 | `/operations/permissions` | `OpsPermissions` | [operations/PermissionGrant.vue](../../frontend/src/views/operations/PermissionGrant.vue) | 角色 `admin` |
| 运维统计 | `/operations/statistics` | `OpsStatistics` | [operations/Statistics.vue](../../frontend/src/views/operations/Statistics.vue) | `ops:read` |

### 平台管理

| 现有入口 | 路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|---|
| 用户管理 | `/system/users` | `Users` | [system/Users.vue](../../frontend/src/views/system/Users.vue) | `user:read` |
| 角色管理 | `/system/roles` | `Roles` | [system/Roles.vue](../../frontend/src/views/system/Roles.vue) | `role:read` |
| 权限管理 | `/system/permissions` | `Permissions` | [system/Permissions.vue](../../frontend/src/views/system/Permissions.vue) | `role:read` |
| 数据字典 | `/system/dictionaries` | `Dictionaries` | [system/Dictionaries.vue](../../frontend/src/views/system/Dictionaries.vue) | `dict:read` |

## 附录 D · 隐藏页面与现有重定向

隐藏页面继续按原入口、书签或业务流程访问。重定向按现有实现执行，测试时同时比对最终路由标识和输入上下文。

| 隐藏页面路径 | 路由标识 | 页面组件 | 路由条件 |
|---|---|---|---|
| `/change-password` | `ChangePassword` | [ChangePassword.vue](../../frontend/src/views/ChangePassword.vue) | 需登录 |
| `/login` | `Login` | [Login.vue](../../frontend/src/views/Login.vue) | 访客可达 |
| `/cmdb/resources` | `Resources` | [cmdb/Resources.vue](../../frontend/src/views/cmdb/Resources.vue) | `cloud_resource:view` |
| `/cloud-resource-center/resources` | `CloudResources` | [cloud-resource-center/Resources.vue](../../frontend/src/views/cloud-resource-center/Resources.vue) | `cloud_resource:view` |
| `/operations/ssh-terminal` | `OpsSshTerminal` | [operations/SshTerminal.vue](../../frontend/src/views/operations/SshTerminal.vue) | `ops:terminal_connect` |
| `/operations/windows-commands` | `OpsWindowsCommands` | [operations/WindowsCommandAudit.vue](../../frontend/src/views/operations/WindowsCommandAudit.vue) | `ops:audit_read` |
| `/operations/windows-services` | `OpsWindowsServices` | [operations/WindowsServiceManagement.vue](../../frontend/src/views/operations/WindowsServiceManagement.vue) | `ops:windows_manage` |
| `/operations/windows-files` | `OpsWindowsFiles` | [operations/WindowsFileAudit.vue](../../frontend/src/views/operations/WindowsFileAudit.vue) | `ops:audit_read` |
| `/system/audit-logs` | `AuditLogs` | [system/AuditLogs.vue](../../frontend/src/views/system/AuditLogs.vue) | `audit:read` |

| 原路径 | 目标路径 | 重定向默认值或参数处理 |
|---|---|---|
| `/` | `/dashboard` | — |
| `/cloud-resource-center` | `/cloud-resource-center/overview` | — |
| `/cloud-resource-center/monitoring` | `/monitoring/overview` | — |
| `/cloud-resource-center/batch` | `/cloud-resource-center/ecs` | `mode=batch` |
| `/cloud-resource-center/lifecycle` | `/cloud-resource-center/tasks` | `view=lifecycle` |
| `/cloud-resource-center/costs` | `/finops/cost-analysis` | — |
| `/finops` | `/finops/overview` | — |
| `/cicd/history` | `/cicd/releases` | `view=finished`，有 view 时沿用；仅提供 status 时为 all |
| `/kubernetes/workloads` | `/kubernetes/workloads/pods` | — |
| `/kubernetes/services` | `/kubernetes/network/services` | — |
| `/kubernetes/ingress` | `/kubernetes/network/ingresses` | — |
| `/kubernetes/workloads-legacy` | `/kubernetes/workloads/deployments` | — |
| `/log-center/linux` | `/log-center/sources` | `source_type=linux` |
| `/log-center/windows` | `/log-center/sources` | `source_type=windows` |
| `/log-center/kubernetes` | `/log-center/sources` | `source_type=kubernetes` |
| `/log-center/applications` | `/log-center/sources` | `source_type=application` |
| `/log-center/fulltext` | `/log-center/search` | — |
| `/log-center/analysis` | `/log-center/search` | — |
| `/automation/playbooks` | `/automation/scripts` | `type=ansible`（以固定 query 替换） |
| `/automation/shell` | `/automation/scripts` | `type=shell`（以固定 query 替换） |
| `/automation/python` | `/automation/scripts` | `type=python`（以固定 query 替换） |
| `/automation/powershell` | `/automation/scripts` | `type=powershell`（以固定 query 替换） |
| `/automation/repository` | `/automation/scripts` | — |
| `/automation/batch` | `/automation/executions` | `view=execute`（以固定 query 替换） |
| `/automation/inspection` | `/automation/templates` | `type=inspection`（以固定 query 替换） |
| `/automation/healing` | `/automation/templates` | `type=healing`（以固定 query 替换） |
| `/automation/deploy` | `/automation/templates` | `type=deploy`（以固定 query 替换） |
| `/automation/history` | `/automation/executions` | `view=history`（以固定 query 替换） |
| `/automation/logs` | `/automation/executions` | `view=logs`（以固定 query 替换） |
| `/automation/statistics` | `/automation/overview` | — |
| `/operations/management` | `/operations/resources` | — |
| `/:pathMatch(.*)*` | `/dashboard` | — |

